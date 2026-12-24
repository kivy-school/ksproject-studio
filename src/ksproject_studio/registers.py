import os

from kivy.factory import Factory
from kivy.logger import Logger

component_register = Factory.register

_MULTI_EXPORT_COMPONENTS = {
    "StudioWidgets": (
        "ActionCard",
        "CheckboxCard",
        "FieldCard",
        "MultilineCard",
        "RadioGroupCard",
        "RadioOption",
        "SectionHeading",
        "StatusPill",
        "StudioCheckbox",
        "StudioRadioButton",
        "StudioToggle",
        "ToggleCard",
    ),
}


def register_components() -> None:
    """Register every component package under ``View/**/components/`` in Kivy Factory."""
    project_root = os.path.dirname(os.path.abspath(__file__))
    view_path = os.path.join(project_root, "View")

    if not os.path.exists(view_path):
        Logger.warning(f"ComponentRegister: 'View' directory not found at {view_path}")
        return

    for root, dirs, _files in os.walk(view_path):
        if os.path.basename(root) != "components":
            continue
        for component_name in dirs:
            if component_name == "__pycache__":
                continue
            target_dir = os.path.join(root, component_name)
            try:
                rel_path = os.path.relpath(target_dir, start=project_root)
            except ValueError:
                Logger.error(f"ComponentRegister: Could not calculate path for {component_name}")
                continue
            module_import_path = rel_path.replace(os.sep, ".")
            names = _MULTI_EXPORT_COMPONENTS.get(component_name, (component_name,))
            for class_name in names:
                try:
                    component_register(class_name, module=module_import_path)
                    Logger.debug(
                        f"ComponentRegister: Registered {class_name} from {module_import_path}"
                    )
                except Exception as e:
                    Logger.error(
                        f"ComponentRegister: Failed to register {class_name}. Error: {e}"
                    )


register_components()
