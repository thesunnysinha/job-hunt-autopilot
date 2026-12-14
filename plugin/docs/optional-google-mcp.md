# Optional: Google's own Workspace MCP servers

The plugin does not bundle these. Your Claude account's Google Drive connector is one click and is what the plugin uses. Use Google's servers only if the connector cannot edit Sheet rows in place and you are willing to set up Google Cloud.

Google publishes remote servers per product. Drive is at `https://drivemcp.googleapis.com/mcp/v1`. Sheets, Gmail and Docs have their own servers (`sheetsmcp`, `gmailmcp`, `docsmcp` under `googleapis.com`); check Google's MCP reference for each exact URL before using it.

Setup per Google's guide:
1. In your own Google Cloud project, enable the product API and its MCP API (for Drive: `drive.googleapis.com` and `drivemcp.googleapis.com`).
2. Configure the OAuth consent screen and create an OAuth client ID and secret.
3. Add the server to your own Claude settings (not to this plugin) with the client ID and secret.

Never commit the client secret. Once the Sheets tools are available in a session, `sheet-tracker` detects them and switches from snapshot mode to live row updates.
