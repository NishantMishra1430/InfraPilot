import typer
import uuid
from typing import Annotated, Any, Dict, Optional
from rich.console import Console
from rich.panel import Panel
from datetime import datetime, timezone
from core.components import CloudProvider

app = typer.Typer(help="InfraPilot")
console = Console()

@app.command("create")
@app.command("cr", hidden=True)
def create_cmd(
    query: Annotated[str, typer.Argument(help="Infrastructure request (e.g.,     'create an encrypted rds postgres')")],
    cloud: Annotated[CloudProvider, typer.Option("--cloud", help="Target cloud     provider")] = CloudProvider.aws,
    name: Annotated[Optional[str], typer.Option("--name", "-n", help="Custom stack folder name")] = None,
    validate: Annotated[bool, typer.Option("--validate/--no-validate", help="Run tflocal validate after generation")] = True,
    audit: Annotated[bool, typer.Option("--audit", help="Run security audit immediately after generation")] = False,
) -> None:
    

if __name__ == "__main__":
    app()