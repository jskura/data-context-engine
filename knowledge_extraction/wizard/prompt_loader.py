"""
Prompt template loader for the Metadata Wizard.

Loads YAML prompt templates from disk and renders them using Jinja2
template substitution. Templates are cached after first load.
"""

import logging
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)


class PromptTemplateLoader:
    """Load and render YAML prompt templates."""

    def __init__(self, prompts_dir: Optional[Path] = None):
        self.prompts_dir = prompts_dir or Path(__file__).parent / "prompts"
        self._templates: Dict[str, Dict] = {}

    def load_template(self, name: str) -> Dict[str, Any]:
        """Load a YAML template by name (cached).

        Args:
            name: Template name (without .yaml extension).

        Returns:
            Parsed YAML content as a dictionary.

        Raises:
            FileNotFoundError: If the template file does not exist.
            yaml.YAMLError: If the YAML is malformed.
        """
        if name not in self._templates:
            path = self.prompts_dir / f"{name}.yaml"
            if not path.exists():
                raise FileNotFoundError(f"Prompt template not found: {path}")
            with open(path) as f:
                self._templates[name] = yaml.safe_load(f)
            logger.debug(f"Loaded prompt template: {name}")
        return self._templates[name]

    def render(self, template_name: str, context: Dict[str, Any]) -> str:
        """Load template and render with Jinja2-style substitution.

        Args:
            template_name: Name of the template to load (without .yaml extension).
            context: Dictionary of variables to substitute into the template.

        Returns:
            Rendered template string.

        Raises:
            FileNotFoundError: If the template file does not exist.
            KeyError: If the template does not contain a 'template' key.
        """
        template_data = self.load_template(template_name)
        template_str = template_data["template"]
        # Use jinja2 for rendering
        from jinja2 import Template, Undefined

        # Create a custom undefined class that renders as empty string
        class SilentUndefined(Undefined):
            def _fail_with_undefined_error(self, *args, **kwargs):
                return ""

            def __str__(self):
                return ""

            def __iter__(self):
                return iter([])

            def __bool__(self):
                return False

            def __len__(self):
                return 0

        template = Template(template_str, undefined=SilentUndefined)
        return template.render(**context)

    def get_system_prompt(self) -> str:
        """Load the system prompt.

        Returns:
            The system prompt instruction text.
        """
        data = self.load_template("system_prompt")
        return data["instruction"]

    def clear_cache(self) -> None:
        """Clear the template cache, forcing reload on next access."""
        self._templates.clear()
