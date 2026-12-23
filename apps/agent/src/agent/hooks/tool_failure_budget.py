"""Ends a turn whose tools keep failing, on an answer the reader sees.

After three failed tool calls in a row the model is told to stop and tell the reader, and a model that
calls a tool anyway gets ``message`` as its answer (see ``mistralai_capabilities.agents.tool_failures``).
App code: tune the bound, or say what is unavailable in your app's words, e.g.
``ToolFailureBudget(message="The data room search is unavailable right now. Please try again later.")``.
"""

from mistralai.agents import agents
from mistralai_capabilities.agents.tool_failures import ToolFailureBudget

hook: agents.Hook = ToolFailureBudget()
