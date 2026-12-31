# llm-ros2-navigator

[![ci](https://github.com/Ashhad-SK/llm-ros2-navigator/actions/workflows/ci.yml/badge.svg)](https://github.com/Ashhad-SK/llm-ros2-navigator/actions/workflows/ci.yml)

Natural-language navigation for **ROS 2 Jazzy** and **Nav2**: type an English command such as *"go to the kitchen, wait 3 seconds, and come back"* and turn it into validated Nav2 waypoint actions. Works offline with a deterministic parser or with OpenAI-compatible (OpenAI, Groq, Ollama, OpenRouter) and Google Gemini REST APIs using only the Python standard library.

## Architecture

```text
Natural Language Command
          |
          v
    LLMPlanner  (OpenAI-compatible / Gemini / offline rule-based)
          |
          v
   Safety Validator  (canonicalizes aliases, checks bounds, max steps, max wait, stop isolation)
          |
          v
   Nav2 BasicNavigator  (executes PoseStamped goals, waits, cancels on stop)
```

![Validated Navigation Plan & Safety Validator Output](docs/nav_plan_demo.png)

## Try in 10 Seconds (No ROS 2 Required)

```bash
git clone https://github.com/Ashhad-SK/llm-ros2-navigator.git
cd llm-ros2-navigator
pip install pyyaml pytest matplotlib

# Run all 21 unit tests
pytest src/llm_ros2_nav/test -v

# Convert an English command to validated Nav2 coordinates + regenerate diagram
PYTHONPATH=src/llm_ros2_nav python3 -m llm_ros2_nav.cli --offline \
  --command "go to the loading dock, wait 5 seconds, and come back" \
  --plot docs/nav_plan_demo.png
```

## Example Output (Offline CLI)

```json
{
  "raw_command": "go to the kitchen, wait 3 seconds, and come back",
  "provider": "rule_based",
  "explanation": "Parsed offline: go to kitchen, wait 3s, return home",
  "steps": [
    {
      "action": "goto",
      "target": "kitchen",
      "x": 2.5,
      "y": 0.0,
      "yaw": 0.0
    },
    {
      "action": "wait",
      "duration_sec": 3.0
    },
    {
      "action": "goto",
      "target": "home",
      "x": 0.0,
      "y": 0.0,
      "yaw": 0.0
    }
  ]
}
```

## Full ROS 2 Jazzy Usage

### Build (Ubuntu 24.04 + ROS 2 Jazzy)

```bash
sudo apt install ros-jazzy-nav2-simple-commander python3-pytest python3-yaml python3-matplotlib python3-colcon-common-extensions
git clone https://github.com/Ashhad-SK/llm-ros2-navigator.git
cd llm-ros2-navigator
source /opt/ros/jazzy/setup.bash && colcon build
source install/setup.bash
```

Or use Docker:

```bash
docker build -t llm-ros2-nav .
docker run -it --rm llm-ros2-nav
```

### Run CLI with Real LLM APIs

```bash
# OpenAI / Groq / OpenRouter / local Ollama
export OPENAI_API_KEY="your-key"
ros2 run llm_ros2_nav nl_cli --provider openai --model gpt-4o-mini --command "head to the pantry"
# Ollama example (no key required on localhost):
ros2 run llm_ros2_nav nl_cli --provider openai --base-url http://localhost:11434/v1 --model llama3.1

# Google Gemini
export GEMINI_API_KEY="your-key"
ros2 run llm_ros2_nav nl_cli --provider gemini --command "inspect the checkpoint then return home"

# Interactive mode (omit --command)
ros2 run llm_ros2_nav nl_cli --offline
```

### Run ROS 2 node

```bash
# Safe dry-run mode (validates and publishes plans to /nl_status without moving the robot)
ros2 launch llm_ros2_nav llm_nav.launch.py provider:=offline dry_run:=true

# Send a command
ros2 topic pub --once /nl_command std_msgs/msg/String "{data: 'go to the kitchen, wait 3 seconds, and come back'}"

# Live Nav2 execution (pair with Ashhad-SK/amr-nav2-gazebo)
ros2 launch llm_ros2_nav llm_nav.launch.py provider:=auto dry_run:=false
```

The default coordinates in `src/llm_ros2_nav/config/locations.yaml` are aligned with [`Ashhad-SK/amr-nav2-gazebo`](https://github.com/Ashhad-SK/amr-nav2-gazebo)'s 12 m × 10 m warehouse world (with a 0.5 m wall margin).

## Safety Checks

`validator.py` rejects any plan that:
- is empty or exceeds `max_steps` (default `15`),
- uses an action outside `goto`, `wait`, `return_home`, `stop`,
- combines `stop` with any other step,
- references an unknown location or one outside `bounds`,
- sets a `wait` duration that is `<= 0`, non-finite, or greater than `max_wait_sec` (default `60s`).

## Verification status

- **Verified locally & in CI (`ros:jazzy`):** `colcon build`, **21/21 `pytest`**, YAML/syntax checks, offline CLI smoke test, and `docs/nav_plan_demo.png` visual verification.
- **Not yet recorded live:** end-to-end execution against a running Gazebo + Nav2 simulation (`dry_run:=false`), and live calls to external OpenAI/Gemini API endpoints (tested via mocked HTTP responses in unit tests).
- Planned: speech-to-text input (Whisper) and richer spatial reasoning using live map occupancy queries.

## License

MIT — see [LICENSE](LICENSE).
