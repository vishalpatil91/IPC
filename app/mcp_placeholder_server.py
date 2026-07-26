import sys
import json

def main():
    """
    A minimal JSON-RPC loop representing a Model Context Protocol (MCP) Stdio server.
    This reads from stdin and responds on stdout.
    """
    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
            
            try:
                request = json.loads(line)
                method = request.get("method")
                req_id = request.get("id")
                
                # Mock response based on standard MCP server handshakes
                if method == "initialize":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {
                                "tools": {}
                            },
                            "serverInfo": {
                                "name": "incident-diagnostic-mcp",
                                "version": "1.0.0"
                            }
                        }
                    }
                elif method == "tools/list":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "tools": [
                                {
                                    "name": "check_infra_health",
                                    "description": "Get detailed metrics for host CPU and memory",
                                    "inputSchema": {
                                        "type": "object",
                                        "properties": {
                                            "host": {"type": "string"}
                                        },
                                        "required": ["host"]
                                    }
                                }
                            ]
                        }
                    }
                else:
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {}
                    }
                
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
            except json.JSONDecodeError:
                continue
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
