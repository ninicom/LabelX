"""
WorkspaceManager — manages the workspace root that hosts multiple projects.

A *Workspace* is a top-level directory containing zero or more LabelX
projects.  Each project lives in its own sub-directory with a
``config.yaml``.

Responsibilities:
  • List / discover projects inside a workspace.
  • Remember the last-opened project (``workspace.yaml``).
  • Create new projects with user-selected tasks.
  • Validate project integrity (``check_project_integrity``).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import yaml

from labelx.core.config import ProjectConfig
from labelx.core.constants import (
    CONFIG_FILENAME,
    TASK_LABEL_DIRS,
    ImageStatus,
    NamingMode,
    Split,
    TaskType,
)
from labelx.core.project_manager import ProjectManager

logger = logging.getLogger(__name__)

# Name of the workspace-level persistence file
WORKSPACE_META = "workspace.yaml"


class WorkspaceManager:
    """
    Manages a workspace directory containing multiple LabelX projects.

    Parameters:
        workspace_dir:  The root directory for the workspace.
    """

    def __init__(self, workspace_dir: str | Path) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self._meta_path = self.workspace_dir / WORKSPACE_META

    # ── Project discovery ────────────────────────────────────────────────
    def list_projects(self) -> List[Dict[str, Any]]:
        """
        Scan the workspace for valid projects.

        Returns a list of dicts with keys:
            name, path, image_count, enabled_tasks, last_modified
        """
        projects: List[Dict[str, Any]] = []

        if not self.workspace_dir.exists():
            return projects

        for child in sorted(self.workspace_dir.iterdir()):
            if not child.is_dir():
                continue
            config_file = child / CONFIG_FILENAME
            if not config_file.exists():
                continue

            try:
                cfg = ProjectConfig.load(config_file)
                tasks = [t.value for t in cfg.enabled_tasks]
                projects.append({
                    "name": cfg.project_name,
                    "path": str(child),
                    "image_count": len(cfg.image_map),
                    "enabled_tasks": tasks,
                    "last_modified": config_file.stat().st_mtime,
                })
            except Exception as e:
                logger.warning("Skipping invalid project %s: %s", child, e)

        return projects

    # ── Project creation ─────────────────────────────────────────────────
    def create_project(
        self,
        project_name: str,
        enabled_tasks: Set[TaskType],
        naming_mode: NamingMode = NamingMode.RENAME,
    ) -> ProjectManager:
        """
        Create a new project inside the workspace.

        The directory scaffold is built based on *enabled_tasks*:
          • ``images/`` is always created for each split.
          • ``label_xxx/`` folders are only created for enabled tasks.

        Raises:
            FileExistsError:  If a project with the same name already exists.
            ValueError:       If no tasks are selected.
        """
        if not project_name.strip():
            raise ValueError("Project name cannot be empty.")

        if not enabled_tasks:
            raise ValueError(
                "At least one task type must be selected."
            )

        project_dir = self.workspace_dir / project_name
        if project_dir.exists():
            raise FileExistsError(
                f"Project directory already exists:\n{project_dir}\n\n"
                "Please choose a different name."
            )

        pm = ProjectManager(
            project_name=project_name,
            root_dir=project_dir,
            naming_mode=naming_mode,
            enabled_tasks=enabled_tasks,
        )
        pm.create_project()

        # Remember as last opened
        self.set_last_project(project_dir)

        logger.info(
            "Created project '%s' at %s with tasks: %s",
            project_name,
            project_dir,
            [t.value for t in enabled_tasks],
        )
        return pm

    # ── Open existing project ────────────────────────────────────────────
    def open_project(self, project_dir: str | Path) -> ProjectManager:
        """
        Load an existing project and set it as last-opened.

        Raises:
            FileNotFoundError:  If config.yaml is missing.
        """
        pm = ProjectManager.load(project_dir)
        self.set_last_project(Path(project_dir))
        return pm

    # ── Delete project ───────────────────────────────────────────────────
    def delete_project(self, project_dir: str | Path) -> None:
        """Remove a project directory entirely (irreversible!)."""
        import shutil
        project_dir = Path(project_dir).resolve()
        if project_dir.exists():
            shutil.rmtree(project_dir)
            logger.info("Deleted project: %s", project_dir)

    # ── Last project persistence ─────────────────────────────────────────
    def get_last_project(self) -> Optional[Path]:
        """Return the path of the last-opened project, or None."""
        if not self._meta_path.exists():
            return None
        try:
            with open(self._meta_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            last = data.get("last_project")
            if last:
                p = Path(last)
                if p.exists() and (p / CONFIG_FILENAME).exists():
                    return p
        except Exception:
            pass
        return None

    def set_last_project(self, project_dir: Path) -> None:
        """Persist the last-opened project path."""
        data: Dict[str, Any] = {}
        if self._meta_path.exists():
            try:
                with open(self._meta_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
            except Exception:
                pass

        data["last_project"] = str(project_dir.resolve())

        self._meta_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._meta_path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    # ── Project integrity check ──────────────────────────────────────────
    @staticmethod
    def check_project_integrity(
        project_dir: str | Path,
    ) -> Dict[str, Any]:
        """
        Verify that a project has all required directories as described
        in its config.yaml.

        Returns:
            {
                "valid": bool,
                "missing": ["train/images", ...],
                "extra_info": str,
            }
        """
        project_dir = Path(project_dir).resolve()
        config_path = project_dir / CONFIG_FILENAME
        result: Dict[str, Any] = {
            "valid": True,
            "missing": [],
            "extra_info": "",
        }

        if not config_path.exists():
            result["valid"] = False
            result["missing"].append(CONFIG_FILENAME)
            result["extra_info"] = "config.yaml not found."
            return result

        try:
            cfg = ProjectConfig.load(config_path)
        except Exception as e:
            result["valid"] = False
            result["extra_info"] = f"Failed to parse config: {e}"
            return result

        # Check images directories
        for split in cfg.splits:
            img_dir = cfg.images_dir(split)
            if not img_dir.exists():
                result["missing"].append(
                    str(img_dir.relative_to(project_dir))
                )

            # Check label directories for enabled tasks
            for task in cfg.enabled_tasks:
                lbl_dir = cfg.label_dir(split, task)
                if not lbl_dir.exists():
                    result["missing"].append(
                        str(lbl_dir.relative_to(project_dir))
                    )

        if result["missing"]:
            result["valid"] = False
            result["extra_info"] = (
                f"{len(result['missing'])} required "
                f"director{'y is' if len(result['missing'])==1 else 'ies are'} missing."
            )

        return result

    # ── Repair ───────────────────────────────────────────────────────────
    @staticmethod
    def repair_project(project_dir: str | Path) -> int:
        """
        Re-create any missing directories for an existing project.
        Returns the number of directories created.
        """
        project_dir = Path(project_dir).resolve()
        config_path = project_dir / CONFIG_FILENAME
        cfg = ProjectConfig.load(config_path)
        created = 0

        for split in cfg.splits:
            img_dir = cfg.images_dir(split)
            if not img_dir.exists():
                img_dir.mkdir(parents=True)
                created += 1
            for task in cfg.enabled_tasks:
                lbl_dir = cfg.label_dir(split, task)
                if not lbl_dir.exists():
                    lbl_dir.mkdir(parents=True)
                    created += 1

        return created
