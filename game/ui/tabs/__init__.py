"""Tabs package untuk Inspector Dock."""
from .tab_companion import TabCompanion
from .tab_search import TabSearch
from .tab_minimax import TabMinimax
from .tab_csp import TabCSP
from .tab_logic import TabLogic
from .tab_planning import TabPlanning
from .tab_uncertainty import TabUncertainty
from .tab_llm_agent import TabLLMAgent
from .tab_multi_agent import TabMultiAgent
from .tab_settings import TabSettings

__all__ = [
    "TabCompanion",
    "TabSearch",
    "TabMinimax",
    "TabCSP",
    "TabLogic",
    "TabPlanning",
    "TabUncertainty",
    "TabLLMAgent",
    "TabMultiAgent",
    "TabSettings",
]

