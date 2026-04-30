# LabelX - Multi-task Vision Labeling System
# ============================================
# A professional labeling tool for Detection, Segmentation, Pose & Classification.

__version__ = "0.1.0"
__author__ = "LabelX Team"

from labelx.core.project_manager import ProjectManager
from labelx.core.config import ProjectConfig
from labelx.core.workspace_manager import WorkspaceManager

__all__ = ["ProjectManager", "ProjectConfig", "WorkspaceManager"]
