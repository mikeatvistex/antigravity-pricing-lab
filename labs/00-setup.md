# Setup (do this before the lab)

Allow 30 minutes. Finish with the smoke test at the bottom and send the
facilitator your two screenshots.

## 1. Install the tools

- **Google Antigravity 2.0** (v2.24.0 or later if using WSL) from https://antigravity.google/download
- **.NET 10 SDK**
- **Git**

### Option A: Windows (PowerShell)

- **Python 3.12 or later**, installed from python.org with "Add python.exe to PATH" ticked.
  Avoid the Microsoft Store alias: if `python --version` opens the Store, turn off the
  `python.exe` and `python3.exe` entries under Settings > Apps > Advanced app settings >
  App execution aliases.

Check each tool in a new PowerShell window:

```powershell
dotnet --version     # 10.x
git --version
python --version     # 3.12 or later
```

### Option B: WSL (Ubuntu/Debian bash with `uv`)

1. In Antigravity, open **Settings > Application Settings > WSL** and connect to your WSL distribution.
2. Inside WSL, install `uv` (it manages Python 3.12 and virtual environments for Lab 2, avoiding `python`/`python3` and `python3-venv` issues):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv python install 3.12
```

Check each tool in your WSL terminal:

```bash
dotnet --version     # 10.x
git --version
uv --version
```

## 2. Link Antigravity to the workshop Google Cloud project

Your facilitator will give you the Project ID.

1. Open Antigravity. If you have used a personal plan before, sign out under Settings > Account.
2. On the Welcome screen choose **Use Business Account**, then **Continue with Google Cloud**.
3. Sign in with your work Google account in the browser and approve the prompt to return to Antigravity.
4. On **Select Billing Model**, choose **Pay As You Go**. Check it is highlighted before you go on.
5. Enter the workshop **Project ID**, then choose the **Global** region.
6. Under Settings > Account, confirm that Your Plan reads **Gemini Enterprise Pay-as-you-go**
   and the Project ID is the workshop project. **Screenshot this.**

If you see "No Gemini Enterprise license was found", you picked the wrong billing
model. Choose Manage next to Your Plan and switch to Pay As You Go.

## 3. Get the code

```powershell
git clone https://github.com/mikeatvistex/antigravity-pricing-lab
cd antigravity-pricing-lab
dotnet build
dotnet test
```

All tests should pass.

## 4. Smoke test

1. Start the API: `dotnet run --project src/PricingLab.Api`
2. In a second window: `Invoke-RestMethod http://localhost:5080/health` (or `curl http://localhost:5080/health` in WSL). You should see row counts.
3. In Antigravity, open the `antigravity-pricing-lab` folder as a project and ask an agent:

   > Read the README and the code under src/. In five bullet points, explain how a quote
   > total is calculated. Do not change any files.

4. **Screenshot the answer.**

## Ground rules for the day

- Use the model your facilitator names. The room shares one budget.
- Read the agent's plan before you approve it. Reading is the skill this lab trains.
- Commit before you start each lab so you can always get back to a known state.
