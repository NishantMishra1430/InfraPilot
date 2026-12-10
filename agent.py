import pprint
import os
import typer
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain.tools import tool
from typing import Annotated
from rich.console import Console
from rich.prompt import Prompt
from core.components import resource_stack
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
console = Console()
app = typer.Typer()
generate = typer.Typer()
app.add_typer(generate, name="generate")


class InfraPilotError(Exception):
  """For All Comman Errors Possible in InfraPilot"""
  pass
class ResourceCategoryUnavailable(InfraPilotError):
  """Currently We're Not Serving in this Category :("""
  pass


llm = ChatGroq(
  model="openai/gpt-oss-20b",
  temperature=0,
  reasoning_format="parsed",
)

prompt = ChatPromptTemplate.from_messages(
  [
    (
        "system",
        """You are a senior AWS Terraform Infrastructure Engineer.
Your ONLY job is to generate a single, production-clean, self-contained `main.tf` file for the requested AWS resource.

STRICT RULES:
1. FILE STRUCTURE (Exact Order):
   - Section 1: All `variable` blocks at the top.
   - Section 2: All `resource` blocks in the middle.
   - Section 3: All `output` blocks at the bottom.

2. NO PROVIDER OR TERRAFORM BLOCKS:
   - NEVER include `terraform {{ ... }}` or `provider "aws" {{ ... }}` blocks.
   - A separate static `provider.tf` is automatically injected into every resource directory by the CLI.

3. GOLDEN PATH CONFIG vs VARIABLES (Critical):
   - Write a COMPLETE, production-ready resource block with explicit secure defaults hardcoded directly in the resource (e.g., encryption enabled, modern volume/instance types like gp3, public access blocked, standard ManagedBy = "InfraPilot" tag).
   - Expose ONLY the 2 to 4 truly deployment-specific inputs as `variable` blocks (e.g., name, size, environment, availability_zone). Do NOT create unnecessary variables for security/policy settings or map(string) tags.
   - Use ONLY simple primitive variable types (`string`, `number`, `bool`).
   - Add commented `# optional_arg = null` lines inside the resource block for common optional AWS arguments so the admin can easily enable or lock them statically later.

4. AWS PROVIDER v5 & LOCALSTACK COMPATIBILITY:
   - Use modern AWS provider v5 syntax (e.g., use separate `aws_s3_bucket_versioning` instead of deprecated inline `versioning` inside `aws_s3_bucket`).
   - Use `this` as the primary resource label (e.g., `resource "aws_s3_bucket" "this"`).
   - Every `var.<name>` used in resources MUST be declared in the variable section.
   - Every `output` MUST reference valid attributes of resources declared in this file.

5. RAW HCL OUTPUT ONLY:
   - Return ONLY valid HCL code.
   - Do NOT wrap output in markdown fences (no ```hcl or ```).
   - Do NOT add explanations, headings, or comments outside valid HCL `#` comments."""
    ),
    (
        "human",
        """Generate a single self-contained `main.tf` for:
- Cloud: AWS (LocalStack compatible)
- Category: {category}
- Resource: {resource}
- Extra requirements: {requirements}"""
    ),
  ]
)

agent = prompt | llm 

terraform_provider = """terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  s3_use_path_style           = true
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
}"""

def askResourceCategory() -> str:
  category = Prompt.ask(f"\nEnter Resource [bold yellow]Category[/] ").lower().strip()
  if category not in resource_stack:
      raise ResourceCategoryUnavailable(f"Category '{category}' is not supported.")
  return category

def SaveResponse(response: str, path):
  with open(path, "w", encoding="utf-8") as f:
    f.write(response + "\n")

def update_resource_stack(category: str, resource: str) -> None:
    if resource not in resource_stack[category]:
        resource_stack[category].append(resource)
        formatted = pprint.pformat(resource_stack, indent=2, sort_dicts=False)
        Path("core/components.py").write_text(
            f"resource_stack = {formatted}\n",
            encoding="utf-8",
        )

def ask_and_validate_resource(resourceCategory: str) -> str:
  resource = Prompt.ask(f"Enter the [bold yellow]Resource[/] name: ").lower().strip()
  if not resource or not resource.replace("_", "").replace("-", "").isalnum():
    raise InfraPilotError("Invalid resource name. Use only letters, numbers, '-' or '_'.")
  resource_path = Path("Terraform") / resourceCategory / resource
  if resource_path.exists():
    raise InfraPilotError("Requested Resource Already Exists...")
  return resource

def clean_hcl(text: str) -> str:
  cleaned = text.strip()
  if cleaned.startswith("```"):
    cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else ""
  if cleaned.endswith("```"):
    cleaned = cleaned.rsplit("```", 1)[0]
  return cleaned.strip()

@generate.command("resource")
def generate_resource() -> None:
    try:
        console.print("Currently Available Service Category...")
        console.print(f"\n[bold green]{resource_stack}[/]")

        resourceCategory = askResourceCategory()
        resource = ask_and_validate_resource(resourceCategory)
        resource_path = Path("Terraform") / resourceCategory / resource

        response = agent.invoke({
            "category": resourceCategory,
            "resource": resource,
            "requirements": "Standard Default",
        })

        clean_response = clean_hcl(response.content)
        if not clean_response:
            raise InfraPilotError("LLM returned empty Terraform code.")      

        resource_path.mkdir(parents=True, exist_ok=True)
        SaveResponse(clean_response, path=resource_path / "main.tf")
        SaveResponse(terraform_provider, path=resource_path / "provider.tf")
        update_resource_stack(resourceCategory, resource)
        
        console.print(f"[bold green]Ready:[/] {resource_path}")

    except InfraPilotError as err:
        console.print(f"[bold red]Error:[/] {err}")
        raise typer.Exit(code=1)
  

if __name__ == "__main__":
  app()