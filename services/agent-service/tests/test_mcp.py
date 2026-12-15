from agent.mcp_server import mcp


def test_mcp_server_registers_the_three_tools():
    names = {tool.name for tool in mcp._tool_manager.list_tools()}
    assert names == {"search_filings", "get_financial_metric", "compare_companies"}
