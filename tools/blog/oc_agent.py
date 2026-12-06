"""Harbor's opencode agent for the OpenCode blog runs (blog/<task>-oc, OpenCode Zen free models; 10 Nov 2026).

Use with --agent-import-path oc_agent:OpenCodeBlog and tools/blog on PYTHONPATH.
Differences from harbor.agents.installed.opencode.OpenCode (Harbor 0.15.0):
- install(): also installs @opencode-ai/plugin (same version as opencode) into ~/.config/opencode during setup.
  OpenCode 1.x installs that package from registry.npmjs.org on its first run (anomalyco/opencode#52144; no flag
  turns it off). In the task that first run is after the egress lock, so the install was refused and retried
  in a tight loop (about 330,000 refused connections in 5 minutes) and the session never finished.
- config: small_model = the trial's model (OpenCode's default title model is the paid opencode/gpt-5.4-nano),
  agent.build.steps = 300 (the instruction's step limit; at the limit OpenCode forces a text-only answer),
  autoupdate off, sharing disabled.
- the model must be a Zen free model: opencode/<id>-free or opencode/big-pickle, or an OpenRouter
  free model openrouter/<vendor>/<model>:free (task blog/kolmo-audio-ctl2-v2-ocor, 10 Nov 2026).
- out-of-memory priority (10 Nov 2026, after GLM trial 2026-11-10__19-12-34 lost its harness): the opencode command and
  its launch shell run at oom_score_adj -1000 and the agent's commands at 0, through $SHELL=/usr/local/bin/agent-shell
  (OpenCode's bash tool uses $SHELL; the wrapper raises its own priority back to 0, then execs /bin/bash). The task
  container's 4 GB cap is unchanged: an agent command that fills it is still the one killed, but the kernel can no
  longer pick OpenCode when a second OOM pass comes before the first victim's memory is freed. Lowering the priority
  needs CAP_SYS_RESOURCE, which the -oc task's compose file grants (tools/blog/make_oc_task.sh); the run fails if it
  cannot be set.
"""

from typing import Any, override

from harbor.agents.installed.opencode import OpenCode
from harbor.environments.base import BaseEnvironment

STEPS = 300
AGENT_SHELL = "/usr/local/bin/agent-shell"
OOM_PREFIX = (
    "echo -1000 > /proc/self/oom_score_adj || { echo 'oc_agent: cannot set oom_score_adj -1000' >&2; exit 97; }; "
    f"export SHELL={AGENT_SHELL}; "
)


class OpenCodeBlog(OpenCode):
    def __init__(self, *args, opencode_config: dict[str, Any] | None = None, **kwargs):
        super().__init__(*args, opencode_config=opencode_config, **kwargs)
        m = self.model_name or ""
        zen_free = m.startswith("opencode/") and (m.endswith("-free") or m == "opencode/big-pickle")
        # OpenRouter :free models (task blog/kolmo-audio-ctl2-v2-ocor; the egress inspector pins the model as well)
        or_free = (m.startswith("openrouter/") and m.endswith(":free") and ":online" not in m
                   and not m.startswith("openrouter/openrouter/") and m.count("/") >= 2)
        if not (zen_free or or_free):
            raise ValueError(f"OpenCodeBlog runs free models only (opencode/<id>-free, opencode/big-pickle, "
                             f"openrouter/<vendor>/<model>:free), got {m!r}")
        if not self._version:
            raise ValueError("OpenCodeBlog needs a pinned opencode version (--ak version=...)")
        base = {"autoupdate": False, "share": "disabled", "small_model": m, "agent": {"build": {"steps": STEPS}}}
        self._opencode_config = self._deep_merge(base, self._opencode_config)

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        await super().install(environment)
        await self.exec_as_root(
            environment,
            command=(
                f"printf '%s\\n' '#!/bin/bash' 'echo 0 > /proc/self/oom_score_adj 2>/dev/null' 'exec /bin/bash \"$@\"' > {AGENT_SHELL} && "
                f"chmod 755 {AGENT_SHELL} && {AGENT_SHELL} -c 'test \"$(cat /proc/self/oom_score_adj)\" = 0'"
            ),
        )
        await self.exec_as_agent(
            environment,
            command=(
                "set -euo pipefail; . ~/.nvm/nvm.sh; mkdir -p ~/.config/opencode && cd ~/.config/opencode && "
                f"printf '%s' '{{\"dependencies\":{{\"@opencode-ai/plugin\":\"{self._version}\"}}}}' > package.json && "
                "npm i --no-audit --no-fund && ls node_modules/@opencode-ai/plugin >/dev/null"
            ),
        )

    @override
    async def exec_as_agent(self, environment: BaseEnvironment, command: str, *args, **kwargs):
        # only the opencode run itself gets the OOM protection (see the module docstring)
        if "opencode --model=" in command:
            command = OOM_PREFIX + command
        return await super().exec_as_agent(environment, command, *args, **kwargs)
