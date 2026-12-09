# Stress Test Plan

Stress tests should exercise complex production conditions and record workload, environment, duration, resource limits, failures, and recovery behavior.

Required scenario families:

- Long narratives with many scenes and interdependent causal events.
- Multiple recurring characters with costume, prop, and physical-state changes.
- Dense camera blocking and spatial continuity constraints.
- Long dialogue and sound-event timelines with synchronization requirements.
- Revisions that change upstream story or character decisions and require downstream updates.
- Missing, malformed, contradictory, or out-of-order module inputs.

Do not report a stress test as PASS without actual execution logs and reproducible inputs. These scenarios remain NOT RUN until executed.
