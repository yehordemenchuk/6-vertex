from langchain_openai import ChatOpenAI

class AutoToolChoiceChatOpenAI(ChatOpenAI):
    """ToolStrategy and with_structured_output force a tool call (tool_choice="any" or a tool name),
    but GLM accepts only tool_choice="auto" (DeepSeek in thinking mode rejects forced choice too).
    Downgrade every forced choice to "auto"; a missing structured answer is handled by the caller."""

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        if tool_choice not in (None, "auto", "none"):
            tool_choice = "auto"

        return super().bind_tools(tools, tool_choice=tool_choice, **kwargs)