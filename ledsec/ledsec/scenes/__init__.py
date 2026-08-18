from .base import MessageScene, Scene, SceneContext
from .appsec_pulse import AppsecPulseScene
from .oss_vulns import OssVulnsScene
from .new_kev import NewKevScene
from .exploit_risk import ExploitRiskScene
from .cwe_trends import CweTrendsScene
from .threat_of_day import ThreatOfDayScene

REGISTRY = {
    "appsec_pulse": AppsecPulseScene,
    "oss_vulns": OssVulnsScene,
    "new_kev": NewKevScene,
    "exploit_risk": ExploitRiskScene,
    "cwe_trends": CweTrendsScene,
    "threat_of_day": ThreatOfDayScene,
}

__all__ = ["REGISTRY", "Scene", "SceneContext", "MessageScene"]
