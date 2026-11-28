# This file was generated with the assistance of an AI coding tool.
"""The OpenCDE module's commands (ADR 0033): ``opencde git`` for the projects' repositories and ``opencde ifc-db`` for
the imported IFC models, added to the core's command line by :func:`register`."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from opencde import cli

if TYPE_CHECKING:
    from opencde.repos.git import Git
    from opencde.settings import Settings

ifcgraph_app = typer.Typer(no_args_is_help=True, help="Inspect and prune the imported IFC models.")
git_app = typer.Typer(no_args_is_help=True, help="The projects' git repositories (ADR 0030).")


def register(app: typer.Typer) -> None:
    app.command()(seed)
    app.add_typer(ifcgraph_app, name="ifc-db")
    app.add_typer(git_app, name="git")
    # Its old names, so that scripts keep working.
    app.add_typer(ifcgraph_app, name="ifc-lpg", hidden=True)
    app.add_typer(ifcgraph_app, name="ifcgraph", hidden=True)


def repositories(settings: Settings) -> Git | None:
    """The projects' repositories (ADR 0030), when the server keeps them."""
    from opencde.repos.git import Git

    return Git(settings.data_dir / "git", settings.git_path, settings.git_timeout_seconds) if settings.git_on else None


@git_app.command("migrate")
def git_migrate(
    project: Annotated[
        str | None, typer.Option("--project", help="The project's id; every project without one.")
    ] = None,
) -> None:
    """Build the history of the versions from before the repositories: each project without a repository gets its
    main from its versions of text files, in the order of their creation. Can be run again."""
    from opencde.bootstrap import make_storage
    from opencde.repos.migrate import migrate

    async def work(store, settings):
        git = repositories(settings)
        if git is None or store.postgres is None:
            raise cli._fail("the repositories need OPENCDE_GIT_ENABLED and the server's own data in PostgreSQL")
        return await migrate(git, store.postgres, make_storage(settings), project)

    for done in cli._run(work):
        if done.skipped:
            print(f"SKIP    {done.project_id}: {done.skipped}")
        else:
            passed = f", {done.passed_over} versions passed over" if done.passed_over else ""
            print(f"OK      {done.project_id}: {done.commits} commits, main {done.head}{passed}")


@ifcgraph_app.command("list")
def ifcgraph_list(project_id: Annotated[str | None, typer.Option("--project")] = None) -> None:
    """List imported models with their state."""
    from opencde.ifcgraph.maintenance import list_models

    async def work(store, _settings):  # the server's records of the models
        return await list_models(store.graph, project_id=project_id, postgres=store.postgres)

    for model in cli._run(work):
        document = model.get("document_id") or model.get("bcf_document_guid") or "-"
        version = model.get("version_index")
        moment = model.get("done_at") or model.get("failed_at") or model.get("created_at") or ""
        print(
            f"{model['id']}  {model['state']:8} {model.get('file_name', ''):32} project {model['project_id']}  "
            f"document {document}{f' v{version}' if version is not None else ''}  {moment}"
        )


@ifcgraph_app.command("prune")
def ifcgraph_prune(
    project_id: Annotated[str | None, typer.Option("--project")] = None,
    everything: Annotated[
        bool, typer.Option("--all", help="Delete every model of the project (needs --project).")
    ] = False,
) -> None:
    """Delete failed models and finished models superseded by a newer version of the same document.
    Queued and running models and the documents themselves stay."""
    from opencde.bootstrap import make_storage
    from opencde.ifcgraph.maintenance import prune_models

    if everything and not project_id:
        raise cli._fail("--all needs --project")
    cli._needs_models()
    result = cli._run_both(
        lambda graphs, settings: prune_models(
            graphs.graph,
            store=graphs.store,
            project_id=project_id,
            everything=everything,
            storage=make_storage(settings),
            postgres=graphs.postgres,
        ),
        models=True,
    )
    print(f"OK      deleted {result['models']} model(s) and {result['entities']} entities")


@ifcgraph_app.command("export")
def ifcgraph_export(
    model_id: str,
    target: Annotated[Path, typer.Argument(help="The file to write.")],
    validate: Annotated[
        bool, typer.Option("--validate/--no-validate", help="Check the file against the IFC standard.")
    ] = True,
    verify: Annotated[bool, typer.Option("--verify", help="Compare the file with the one that was uploaded.")] = False,
    geometry: Annotated[
        bool, typer.Option("--geometry", help="With --verify, also build and compare the meshes.")
    ] = False,
) -> None:
    """Write a model back as an IFC file from what the graph holds, and validate it. Only a model converted with
    OPENCDE_IFC_DB_LOSSLESS can be."""
    from ifc_db.exporter import NotExportable

    from opencde.bootstrap import make_storage
    from opencde.ifcgraph.service import IfcGraphService

    cli._needs_models()

    async def work(graphs, settings):
        service = IfcGraphService(
            graphs.graph, make_storage(settings), settings, store=graphs.store, postgres=graphs.postgres
        )
        instances = await service.export(model_id, target)
        found = await service.validate_against_upload(model_id, target) if validate else None
        answer = await service.compare_with_upload(model_id, target, geometry=geometry) if verify else None
        return instances, found, answer

    try:
        instances, found, answer = cli._run_both(work, models=True)
    except typer.Exit:
        raise
    except (NotExportable, RuntimeError, ValueError, OSError) as exc:
        raise cli._fail(str(exc)[:500]) from exc
    print(f"OK      wrote {target}: {instances} instances")
    if answer is not None:
        for check in answer["checks"]:
            word = {True: "OK", False: "DIFFERS", None: "UNKNOWN"}[check["passed"]]
            print(f"{word:7} {check['name']}{': ' + check['detail'] if check['detail'] else ''}")
    if found is not None:
        word = "INVALID" if found["new_count"] else "OK"
        print(f"{word:7} validation: {found['new_count']} issues the upload does not have, {found['issues']} in all")
        for issue in found["new"]:
            at = f"#{issue['instance']} " if issue["instance"] is not None else ""
            print(f"        {at}{' '.join(issue['message'].split())[:400]}")  # the rule can come many lines in
    if answer is not None and not answer["same_model"]:
        raise cli._fail("the file does not hold the same model as the upload")
    if found is not None and found["new_count"]:
        raise cli._fail("the file breaks the IFC standard in ways the upload does not")


def seed(
    password: Annotated[
        str | None, typer.Option(help="Use this password for every demo user instead of random ones.")
    ] = None,
    reset: Annotated[bool, typer.Option(help="DELETE EVERYTHING in the database first. Development only.")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm --reset without a prompt.")] = False,
) -> None:
    """Load demonstration users, projects, clients, the sample model and a topic into an empty database."""
    from opencde.cde import seed as seeding
    from opencde.graph.cleanup import is_empty, wipe
    from opencde.postgres import tables
    from opencde.storage import LocalStorage

    async def work(graphs, settings):
        if reset:
            if settings.is_production:
                raise cli._fail("--reset is not available in production")
            if not yes and not typer.confirm("This deletes ALL data in the database. Continue?"):
                raise typer.Exit(code=1)
            for graph in graphs.distinct():
                await wipe(graph)
            if graphs.postgres is not None:
                await tables.wipe(graphs.postgres)
        elif graphs.postgres is not None and graphs.models and not await is_empty(graphs.graph):
            raise cli._fail("the IFC graph is not empty; seeding only runs into empty databases")
        storage = LocalStorage(settings.data_dir)
        try:
            loaded = await seeding.seed(
                graphs.store,
                storage=storage,
                shared_password=password,
                public_redirects=["http://127.0.0.1/callback", "http://127.0.0.1:8080/callback"]
                if settings.allow_localhost_redirects
                else None,
                allow_localhost_redirects=settings.allow_localhost_redirects,
                id_prefix=settings.server_assigned_id_prefix,
                max_image_bytes=settings.max_image_bytes,
                postgres=graphs.postgres,
            )
        except seeding.SeedError as exc:
            raise cli._fail(str(exc)) from None
        model = (
            await seeding.build_sample_graph(
                graphs.graph, storage, settings, loaded, store=graphs.store, postgres=graphs.postgres
            )
            if settings.ifcgraph_enabled
            else None
        )
        return loaded, model

    result, model = cli._run_both(work)
    typer.secho("Demonstration data loaded. Passwords are shown once; store them now.", fg=typer.colors.GREEN)
    for username, pw in result.passwords.items():
        print(f"  user      {username:20} password {pw}")
    for name, project_id in result.projects.items():
        print(f"  project   {name:20} {project_id}")
    print(f"  client    public               {result.public_client_id}")
    print(
        f"  client    confidential         {result.confidential_client_id}  secret {result.confidential_client_secret}"
    )
    print(f"  document  {seeding.SAMPLE_MODEL_FILE_NAME:20} {result.document_id}  (Building permit, version 1)")
    print(f"  topic     {'ISSUE-0001':20} {result.topic_guid}  viewpoint {result.viewpoint_guid}")
    print(f"  comment   {'':20} {result.comment_guid}")
    if model is not None:
        ending = f"{model.get('entities')} entities" if model["state"] == "done" else f"not built: {model.get('error')}"
        print(f"  graph     {seeding.SAMPLE_MODEL_FILE_NAME:20} {ending}")
