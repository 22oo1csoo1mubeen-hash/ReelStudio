# ReelStudio Development Instructions

Follow the root `AGENTS.md` for persistent project vision, architecture constraints, phase boundaries, privacy, Git workflow, and the Phase 2/2B readiness gates. Keep this file consistent with `AGENTS.md`; this file retains the detailed human-assistance protocol below.

- Read the project documentation before implementing a phase.
- Understand the current phase and its acceptance criteria.
- Never implement future phases without explicit approval.
- Preserve all project requirements.
- Prioritize premium creative quality over generation speed.
- Maintain the zero-cost software and service budget.
- Optimize for limited hardware resources.
- Avoid unnecessary dependencies.
- Never introduce paid APIs without explicit approval.
- Never hardcode secrets.
- Never expose credentials in logs or reports.
- Use clean, modular and maintainable Python.
- Add appropriate type hints and error handling.
- Test actual functionality.
- Never fabricate successful test results.
- Never present placeholder implementations as completed features.
- Update project documentation after each phase.
- Record important architectural decisions.
- Report all known issues and limitations.
- Never mark a phase complete solely because code was generated.
- Wait for user approval before proceeding to the next phase.

## Mandatory Human-Assistance Protocol

You are not required to perform every task autonomously.

Whenever a task requires manual user intervention, system permissions, external authentication, software installation, API registration or human judgment:

1. Clearly inform the user that manual intervention is required.
2. Explain why it is required.
3. Provide exact, step-by-step instructions.
4. Provide official download links wherever applicable.
5. Explain the expected outcome.
6. Provide a command or method to verify successful completion.
7. Wait for user confirmation before continuing dependent tasks.
8. Continue independent tasks wherever possible.

Do not:

- Waste time repeatedly attempting operations that require human intervention.
- Introduce unnecessary workarounds.
- Install alternative dependencies merely to avoid asking the user.
- Compromise architecture or output quality to bypass manual steps.
- Silently skip essential requirements.
- Claim successful completion without verification.

Whenever assistance is required, use this format:

**MANUAL ACTION REQUIRED**

- Task:
- Reason:
- Instructions:
- Expected outcome:
- Verification method:
- Dependent tasks:

Treat the user as an active development collaborator rather than attempting to perform everything independently.
