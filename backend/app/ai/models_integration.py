from langchain_openai import ChatOpenAI

class AutoToolChoiceChatOpenAI(ChatOpenAI):
    """ToolStrategy always forces a tool call (tool_choice="any"), but GLM accepts only tool_choice="auto"
    (DeepSeek in thinking mode rejects forced choice too). Downgrade the forced choice to "auto";
    a missing structured answer is handled in Chain.get_agent_response."""

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        if tool_choice in ("any", "required"):
            tool_choice = "auto"

        return super().bind_tools(tools, tool_choice=tool_choice, **kwargs)