# VINspector 🔍🚗

**Your Auto Detective** - AI-powered vehicle investigation agent that uncovers hidden issues before you buy a used car.

![VINspector Workflow](workflow.png)

---

## What is VINspector?

VINspector is an AI agent that investigates used vehicles using real government data, live web scraping, and computer vision to help you avoid buying a lemon. Think of it as having a paranoid detective friend who really doesn't want you to get scammed.

**Key Features:**
- 🔍 **Real NHTSA Government Data** - Actual recalls & complaints from federal database
- 💰 **Live Price Analysis** - Scrapes AutoTrader, CarGurus, Cars.com for market comparison
- 📸 **AI Photo Damage Detection** - Claude Sonnet analyzes vehicle photos for hidden damage
- 🚨 **Red/Yellow/Green Flags** - Clear visual indicators for decision-making
- 📊 **Price Comparison Charts** - Visual market analysis with source attribution
- 📅 **Inspection Scheduler** - Google Calendar integration with customizable checklist
- ✅ **Final Verdict** - Thumbs up/down recommendation (Proceed/Caution/Walk Away)

---

## How It Works

1. **Upload** - Photos, Carfax, VIN, or just make/model/year
2. **Investigate** - Agent queries NHTSA API, scrapes pricing sites, analyzes photos
3. **Analyze** - 7 investigation tools run in parallel (VIN decode, recalls, pricing, flood detection, etc.)
4. **Report** - Clear verdict with red/yellow/green flags and actionable next steps

**Time to results:** ~30 seconds

---

## Quick Start

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) package manager
- Databricks workspace (for Claude Sonnet access)

### Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/vinspector.git
cd vinspector

# Run quickstart setup
uv run quickstart --profile YOUR_DATABRICKS_PROFILE

# Start the agent
uv run python agent_server/start_server.py
```

Visit **http://localhost:8000** in your browser

We recommend using AI coding assistants (Claude Code, Cursor, GitHub Copilot) to customize and deploy this template. Agent Skills in `.claude/skills/` provide step-by-step guidance for common tasks like setup, adding tools, and deployment. These skills are automatically detected by Claude, Cursor, and GitHub Copilot.

## Quick start

Run the `uv run quickstart` script to quickly set up your local environment and start the agent server. At any step, if there are issues, refer to the manual local development loop setup below.

This script will:

1. Verify uv, nvm, and Databricks CLI installations
2. Configure Databricks authentication
3. Configure agent tracing, by creating and linking an MLflow experiment to your app
4. Start the agent server and chat app

```bash
uv run quickstart
```

After the setup is complete, you can start the agent server and the chat app locally with:

```bash
uv run start-app
```

This will start the agent server and the chat app at http://localhost:8000.

**Next steps**: see [modifying your agent](#modifying-your-agent) to customize and iterate on the agent code.

## Manual local development loop setup

1. **Set up your local environment**
   Install `uv` (python package manager), `nvm` (node version manager), and the Databricks CLI:

   - [`uv` installation docs](https://docs.astral.sh/uv/getting-started/installation/)
   - [`nvm` installation](https://github.com/nvm-sh/nvm?tab=readme-ov-file#installing-and-updating)
     - Run the following to use Node 20 LTS:
       ```bash
       nvm use 20
       ```
   - [`databricks CLI` installation](https://docs.databricks.com/aws/en/dev-tools/cli/install)

2. **Set up local authentication to Databricks**

   In order to access Databricks resources from your local machine while developing your agent, you need to authenticate with Databricks. Choose one of the following options:

   **Option 1: OAuth via Databricks CLI (Recommended)**

   Authenticate with Databricks using the CLI. See the [CLI OAuth documentation](https://docs.databricks.com/aws/en/dev-tools/cli/authentication#oauth-user-to-machine-u2m-authentication).

   ```bash
   databricks auth login
   ```

   Set the `DATABRICKS_CONFIG_PROFILE` environment variable in your .env file to the profile you used to authenticate:

   ```bash
   DATABRICKS_CONFIG_PROFILE="DEFAULT" # change to the profile name you chose
   ```

   **Option 2: Personal Access Token (PAT)**

   See the [PAT documentation](https://docs.databricks.com/aws/en/dev-tools/auth/pat#databricks-personal-access-tokens-for-workspace-users).

   ```bash
   # Add these to your .env file
   DATABRICKS_HOST="https://host.databricks.com"
   DATABRICKS_TOKEN="dapi_token"
   ```

   See the [Databricks SDK authentication docs](https://docs.databricks.com/aws/en/dev-tools/sdk-python#authenticate-the-databricks-sdk-for-python-with-your-databricks-account-or-workspace).

3. **Create and link an MLflow experiment to your app**

   Create an MLflow experiment to enable tracing and version tracking. This is automatically done by the `uv run quickstart` script.

   Create the MLflow experiment via the CLI:

   ```bash
   DATABRICKS_USERNAME=$(databricks current-user me | jq -r .userName)
   databricks experiments create-experiment /Users/$DATABRICKS_USERNAME/agents-on-apps
   ```

   Make a copy of `.env.example` to `.env` and update the `MLFLOW_EXPERIMENT_ID` in your `.env` file with the experiment ID you created. The `.env` file will be automatically loaded when starting the server.

   ```bash
   cp .env.example .env
   # Edit .env and fill in your experiment ID
   ```

   See the [MLflow experiments documentation](https://docs.databricks.com/aws/en/mlflow/experiments#create-experiment-from-the-workspace).

4. **Test your agent locally**

   Start up the agent server and chat UI locally:

   ```bash
   uv run start-app
   ```

   Query your agent via the UI (http://localhost:8000) or REST API:

   **Advanced server options:**

   ```bash
   uv run start-server --reload   # hot-reload the server on code changes
   uv run start-server --port 8001 # change the port the server listens on
   uv run start-server --workers 4 # run the server with multiple workers
   ```

   - Example streaming request:
     ```bash
     curl -X POST http://localhost:8000/invocations \
     -H "Content-Type: application/json" \
     -d '{ "input": [{ "role": "user", "content": "hi" }], "stream": true }'
     ```
   - Example non-streaming request:
     ```bash
     curl -X POST http://localhost:8000/invocations  \
     -H "Content-Type: application/json" \
     -d '{ "input": [{ "role": "user", "content": "hi" }] }'
     ```

## Modifying your agent

See the [OpenAI Agents SDK documentation](https://platform.openai.com/docs/guides/agents-sdk) for more information on how to edit your own agent.

Required files for hosting with MLflow `AgentServer`:

- `agent.py`: Contains your agent logic. Modify this file to create your custom agent. For example, you can [add agent tools](https://docs.databricks.com/aws/en/generative-ai/agent-framework/agent-tool) to give your agent additional capabilities
- `start_server.py`: Initializes and runs the MLflow `AgentServer` with agent_type="ResponsesAgent". You don't have to modify this file for most common use cases, but can add additional server routes (e.g. a `/metrics` endpoint) here

**Common customization questions:**

**Q: Can I add additional files or folders to my agent?**
Yes. Add additional files or folders as needed. Ensure the script within `pyproject.toml` runs the correct script that starts the server and sets up MLflow tracing.

**Q: How do I add dependencies to my agent?**
Run `uv add <package_name>` (e.g., `uv add "mlflow-skinny[databricks]"`). See the [python pyproject.toml guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#dependencies-and-requirements).

**Q: Can I add custom tracing beyond the built-in tracing?**
Yes. This template uses MLflow's agent server, which comes with automatic tracing for agent logic decorated with `@invoke()` and `@stream()`. It also uses [MLflow autologging APIs](https://mlflow.org/docs/latest/genai/tracing/#one-line-auto-tracing-integrations) to capture traces from LLM invocations. However, you can add additional instrumentation to capture more granular trace information when your agent runs. See the [MLflow tracing documentation](https://docs.databricks.com/aws/en/mlflow3/genai/tracing/app-instrumentation/).

**Q: How can I extend this example with additional tools and capabilities?**
This template can be extended by integrating additional MCP servers, Vector Search Indexes, UC Functions, and other Databricks tools. See the ["Agent Framework Tools Documentation"](https://docs.databricks.com/aws/en/generative-ai/agent-framework/agent-tool).

## Evaluating your agent

Evaluate your agent by calling the invoke function you defined for the agent locally.

- Update your `evaluate_agent.py` file with the preferred evaluation dataset and scorers.

Run the evaluation using the evaluation script:

```bash
uv run agent-evaluate
```

After it completes, open the MLflow UI link for your experiment to inspect results.

## Deploying to Databricks Apps

This template uses [Databricks Asset Bundles (DABs)](https://docs.databricks.com/aws/en/dev-tools/bundles/) for deployment. The `databricks.yml` file defines the app configuration and resource permissions.

Ensure you have the [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/tutorial) installed and configured.

1. **Run the pre-flight check**

   Start the agent locally, send a test request, and verify the response to catch configuration and code errors early:

   ```bash
   uv run preflight
   ```

2. **Validate the bundle configuration**

   Catch any configuration errors before deploying:

   ```bash
   databricks bundle validate
   ```

3. **Deploy the bundle**

   This uploads your code and configures resources (MLflow experiment, serving endpoints, etc.) defined in `databricks.yml`:

   ```bash
   databricks bundle deploy
   ```

4. **Start or restart the app**

   ```bash
   databricks bundle run agent_openai_agents_sdk
   ```

   > **Note:** `bundle deploy` only uploads files and configures resources. `bundle run` is **required** to actually start/restart the app with the new code.

   To grant access to additional resources (serving endpoints, genie spaces, UC Functions, Vector Search), add them to `databricks.yml` and redeploy. See the [Databricks Apps resources documentation](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/resources).

   **On-behalf-of (OBO) User Authentication**: Use `get_user_workspace_client()` from `agent_server.utils` to authenticate as the requesting user instead of the app service principal. See the [OBO authentication documentation](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth?language=Streamlit#retrieve-user-authorization-credentials).

5. **Query your agent hosted on Databricks Apps**

   You must use a Databricks OAuth token to query agents hosted on Databricks Apps. See [Query an agent](https://docs.databricks.com/aws/en/generative-ai/agent-framework/query-agent) for full details.

   **Using the Databricks OpenAI client (Python):**

   ```bash
   uv pip install databricks-openai
   ```

   ```python
   from databricks.sdk import WorkspaceClient
   from databricks_openai import DatabricksOpenAI

   w = WorkspaceClient()
   client = DatabricksOpenAI(workspace_client=w)

   # Non-streaming
   response = client.responses.create(
       model="apps/<app-name>",
       input=[{"role": "user", "content": "hi"}],
   )
   print(response)

   # Streaming
   streaming_response = client.responses.create(
       model="apps/<app-name>",
       input=[{"role": "user", "content": "hi"}],
       stream=True,
   )
   for chunk in streaming_response:
       print(chunk)
   ```

   **Using curl:**

   ```bash
   # Generate an OAuth token
   databricks auth login --host <https://host.databricks.com>
   databricks auth token
   ```

   ```bash
   # Streaming request
   curl --request POST \
     --url <app-url>.databricksapps.com/responses \
     --header "Authorization: Bearer <oauth-token>" \
     --header "Content-Type: application/json" \
     --data '{
       "input": [{ "role": "user", "content": "hi" }],
       "stream": true
     }'
   ```

   ```bash
   # Non-streaming request
   curl --request POST \
     --url <app-url>.databricksapps.com/responses \
     --header "Authorization: Bearer <oauth-token>" \
     --header "Content-Type: application/json" \
     --data '{
       "input": [{ "role": "user", "content": "hi" }]
     }'
   ```

For future updates, run `databricks bundle deploy` and `databricks bundle run agent_openai_agents_sdk` to redeploy.

### Common Issues

- **`databricks bundle deploy` fails with "An app with the same name already exists"**

  This happens when an app with the same name was previously created outside of DABs. To fix, bind the existing app to your bundle:

  ```bash
  # 1. Get the existing app's config (note the budget_policy_id if present)
  databricks apps get <app-name> --output json | jq '{name, budget_policy_id, description}'

  # 2. Update databricks.yml to include budget_policy_id if it was returned above

  # 3. Bind the existing app to your bundle
  databricks bundle deployment bind agent_openai_agents_sdk <app-name> --auto-approve

  # 4. Deploy
  databricks bundle deploy
  ```

  Alternatively, delete the existing app and deploy fresh: `databricks apps delete <app-name>` (this permanently removes the app's URL and service principal).

- **`databricks bundle deploy` fails with "Provider produced inconsistent result after apply"**

  The existing app has server-side configuration (like `budget_policy_id`) that doesn't match your `databricks.yml`. Run `databricks apps get <app-name> --output json` and sync any missing fields to your `databricks.yml`.

- **App is running old code after `databricks bundle deploy`**

  `bundle deploy` only uploads files and configures resources. You must run `databricks bundle run agent_openai_agents_sdk` to actually start/restart the app with the new code.

### FAQ

- For a streaming response, I see a 200 OK in the logs, but an error in the actual stream. What's going on?
  - This is expected behavior. The initial 200 OK confirms stream setup; streaming errors don't affect this status.
- When querying my agent, I get a 302 error. What's going on?
  - Use an OAuth token. PATs are not supported for querying agents.

---

## Technology Stack

**AI & Backend:**
- [OpenAI Agents SDK](https://github.com/openai/swarm) with Claude Sonnet 4.5
- [MLflow](https://mlflow.org/) for agent serving & tracking
- [FastAPI](https://fastapi.tiangolo.com/) for web server
- [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/) for web scraping

**Data Sources:**
- [NHTSA API](https://vpic.nhtsa.dot.gov/api/) - Government vehicle database (FREE)
- AutoTrader, CarGurus, Cars.com - Live price scraping with fallback simulation
- Claude Sonnet - Vision AI for photo damage analysis

**Frontend:**
- Vanilla JavaScript (no framework overhead)
- Modern CSS with minimalist cyan theme
- Responsive design

---

## Features in Detail

### 1. Price Analysis
- Scrapes 15-20 real listings per source
- Aggregates data from multiple platforms
- Adjusts for mileage differences
- **Cites sources**: "Based on 8 AutoTrader, 6 CarGurus, 5 Cars.com"
- Visual chart showing market range vs asking price

### 2. Recall & Complaint Search
- Real NHTSA federal database
- Active recall campaigns with details
- Consumer complaint statistics
- Critical "Park It" recalls highlighted

### 3. Photo Damage Detection
- Analyzes panels, paint, rust, gaps
- Detects previous collision repair
- Identifies flood damage indicators
- Provides damage severity assessment

### 4. Final Verdict System
- **✅ PROCEED** - Good buy if inspected (thumbs up)
- **⚠️ CAUTION** - Concerns to address first (thumbs down)
- **🛑 WALK AWAY** - Too many red flags (thumbs down)

### 5. Inspection Scheduler
- Customizable checklist (all items unchecked by default)
- Downloads .ics calendar file
- **Google Calendar link** - Pre-filled event with checklist in description
- One-click scheduling

---

## Project Structure

```
vinspector/
├── agent_server/
│   ├── agent.py              # Main agent logic & instructions
│   ├── start_server.py       # FastAPI server + UI
│   ├── nhtsa_api.py          # Real NHTSA government API integration
│   ├── price_scraper.py      # Web scraping for pricing data
│   ├── investigation_data.py # Simulated fallback data
│   └── static/
│       ├── mascot.png        # Detective character
│       ├── up.png           # Thumbs up verdict image
│       └── down.png         # Thumbs down verdict image
├── scripts/
│   ├── quickstart.py        # One-command setup
│   └── discover_tools.py    # Workspace resource discovery
├── .gitignore
├── pyproject.toml
├── databricks.yml           # Databricks bundle config
└── README.md
```

---

## Configuration

### Environment Variables

Create a `.env` file (or use `uv run quickstart`):

```bash
DATABRICKS_CONFIG_PROFILE=your-profile
DATABRICKS_HOST=https://your-workspace.databricks.com
DATABRICKS_TOKEN=dapi...
AGENT_MODEL=databricks-meta-llama-3-3-70b-instruct
```

### Web Scraping

**⚠️ Important:** Web scraping may violate Terms of Service. This is for educational/demo purposes.

- Uses `requests + BeautifulSoup` with browser headers
- 2-second delays between requests (respectful scraping)
- Automatic fallback to simulation if blocked
- Console logs show which sources succeeded/failed

---

## Deployment

### Local Development
```bash
uv run python agent_server/start_server.py
```

### Databricks Apps (Production)
```bash
databricks bundle deploy
databricks bundle run vinspector
```

See [AGENTS.md](AGENTS.md) for detailed deployment instructions.

---

## Web Scraping Details

VINspector uses `requests + BeautifulSoup` to scrape live prices from AutoTrader, CarGurus, and Cars.com with browser-like headers and 2-second delays. If blocked, it falls back to simulated data and tells you which source it used.

---

## Contributing

Contributions welcome! This is an educational project showcasing:
- OpenAI Agents SDK patterns
- Real-time web scraping with fallbacks
- Vision AI integration (Claude Sonnet)
- FastAPI + MLflow agent serving
- Modern minimalist UI design

---

## License

MIT License - Use freely for educational and personal projects.

**Disclaimer:** Web scraping may violate Terms of Service. Use responsibly and at your own risk. For production use, consider official APIs or licensed data sources.

---

## Credits

**Built with:**
- [Claude Sonnet 4.5](https://www.anthropic.com/claude) by Anthropic
- [OpenAI Agents SDK](https://github.com/openai/swarm)
- [MLflow](https://mlflow.org/)
- [NHTSA API](https://vpic.nhtsa.dot.gov/)

**Mascot:** Detective fox character created with AI

---

**VINspector** - Because "I have a good feeling about this car" is not due diligence. 🕵️‍♂️
