#!/usr/bin/env node
// rpforge-mcp: the free RPForge Script Checker as an MCP server over stdio.
// stdout carries the protocol, so anything for people goes to stderr.
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

import { createServer } from "./server.js";

const server = createServer();
server.connect(new StdioServerTransport()).catch((err: unknown) => {
  console.error(`rpforge-mcp could not start: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
});
