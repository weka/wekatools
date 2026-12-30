import sys
from importlib.metadata import EntryPoint, entry_points

import click

from wekatools import __version__
from wekatools.self_update import self_update

# A tool library becomes a subcommand by declaring an entry point in this group that
# names its main(argv); wekatools needs no change to pick it up.
COMMAND_GROUP = "wekatools.commands"

# wekatools' own commands; a tool can't take their names.
BUILTINS: dict[str, click.Command] = {"self-update": self_update}


def _tools() -> dict[str, EntryPoint]:
    return {ep.name: ep for ep in entry_points(group=COMMAND_GROUP)}


def _print_versions(ctx: click.Context, _param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    click.echo(f"wekatools {__version__}")
    for name, ep in sorted(_tools().items()):
        click.echo(f"  {name}: {ep.dist.name} {ep.dist.version}" if ep.dist else f"  {name}")
    ctx.exit()


def _run_tool(name: str, ep: EntryPoint) -> click.Command:
    summary = ep.dist.metadata["Summary"] if ep.dist else ""

    # The tool parses its own arguments, --help included, so Click passes them through untouched.
    @click.command(
        name=name,
        help=summary,
        short_help=summary,
        add_help_option=False,
        context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
    )
    @click.argument("args", nargs=-1, type=click.UNPROCESSED)
    def run(args: tuple[str, ...]) -> None:
        main = ep.load()
        # Tools name themselves in usage and errors from sys.argv[0]. argparse (3.14+) also
        # prefixes the interpreter when __main__ has a module spec, as it does inside the PEX
        # binary; dropping the spec is safe because no tool uses multiprocessing, its other reader.
        sys.argv = [f"wekatools {name}", *args]
        main_module = sys.modules.get("__main__")
        if main_module is not None:
            main_module.__spec__ = None
        sys.exit(main(list(args)))

    return run


class _ToolGroup(click.Group):
    def list_commands(self, ctx: click.Context) -> list[str]:
        return sorted(_tools().keys() | BUILTINS.keys())

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        if cmd_name in BUILTINS:
            return BUILTINS[cmd_name]
        ep = _tools().get(cmd_name)
        return _run_tool(cmd_name, ep) if ep else None


@click.group(cls=_ToolGroup, context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--version",
    is_flag=True,
    expose_value=False,
    is_eager=True,
    callback=_print_versions,
    help="Show the version of wekatools and of each tool, then exit.",
)
def cli() -> None:
    """WEKA field tools. Run `wekatools <tool> --help` for a tool's own options."""


def main(argv: list[str] | None = None) -> None:
    cli.main(args=argv, prog_name="wekatools")
