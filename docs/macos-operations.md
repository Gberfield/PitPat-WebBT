# macOS operations

How to run, update, repair and test the installed Mac setup. For first-time setup
and the safety limits, read the [macOS section of the README](../README.md#macos).
For what was tested and when, read the [acceptance checklist](macos-acceptance.md).

## What is installed

| Item | Location | Notes |
| --- | --- | --- |
| Safety helper | `~/Applications/PitPat.app/Contents/Helpers/PitPat Safety.app` | Signed separately and run by launchd |
| Menu bar app | `~/Applications/PitPat.app` | Contains the safety helper |
| Services | `~/Library/LaunchAgents/com.gberfield.pitpat.{safety,bridge}.plist` | Start when the menu bar app opens, stop when it quits, never at login |
| Command | `~/.local/bin/pitpat` | |
| Install manifest | `~/.local/state/pitpat/install-macos.json` | Needed for rollback |
| Logs | `~/Library/Logs/PitPat/` | `safety.log` captures Stop and fault events |

The services and `pitpat` run the code in this repository folder through its
`.venv`. So:

- Keep the checkout on `main`. Switching branches changes what the installed
  services run the next time they start.
- Moving the repository folder breaks the install. Roll back first, move it, then
  install again.

## Daily use

1. Open **PitPat** from Spotlight, Finder or the Dock (or run `pitpat controls`).
   Opening the menu bar app starts both services; the popover shows
   **Disconnected** within a few seconds. If it stays on **Application
   unavailable**, see Troubleshooting.
2. Press **Connect**, then **Start**.
3. Finish with **Stop & Disconnect**, then **Quit PitPat menu bar**.

Quitting the menu bar app stops both services. If a treadmill is still connected,
it first sends Stop & Disconnect, even when the dashboard controls the belt. If
that Stop isn't confirmed, the safety service still stops the belt as it shuts
down, and the next Connect asks you to confirm Stop and acknowledge recovery.

`pitpat services-stop` also stops the services. It does not stop the belt, so use
**Stop & Disconnect** first.

After a crash or freeze, the next session may ask you to confirm Stop and
acknowledge recovery before Start works. That is intended. Nothing restarts motion
on its own.

## Updating

| What changed | What to do |
| --- | --- |
| Python or dashboard files | `uv sync --locked`, then `pitpat services-stop` and `pitpat controls` |
| Swift code, app bundles, launchd plists or the `pitpat` script | Reinstall, below |

## Reinstalling

Keep the old manifest until rollback succeeds. If the entire standalone
`PitPat Safety.app` is missing from a version 1 installation, rollback restores
any earlier files backed up for that app. If there was no earlier copy, the
app stays absent. Rollback prepares the entire missing app in a temporary
directory first. If writing a backup fails, retry with the same manifest.
A partial deletion or edited file can still trigger a drift
error. Stop on that error and preserve the manifest and remaining files.

The installer signs both bundles in a temporary directory before writing
the installation or its manifest. If signing fails, the previous installation
stays in place. If another installation creates the manifest first, the
installer leaves it intact and stops. Check which installation owns that
manifest before proceeding. Keep the manifest outside both apps and away
from the command and LaunchAgent paths. The installer checks for overlap
through macOS volume aliases even when destination folders do not yet exist.

After writing the files, the installer checks the destination before and
after strict, recursive signature verification. This catches changes during
verification, including a restored standalone helper or altered LaunchAgent
permissions. The checks do not lock out concurrent writers. If verification
fails, leave the agents unloaded, keep the manifest, and inspect the reported
change and any `codesign` diagnostic before rolling back.
Rollback preserves files added outside the plan and refuses changes to
managed files. A successful check covers the files at verification time.

The installer compares file permissions as well as contents. Reinstalling
can repair a missing execute bit even when the launcher bytes are unchanged.
If files or permissions change during signing, inspect the change and run
a fresh plan before trying again.

For a Siri build, preserve the Xcode-built menu bar app and launcher before
rebuilding. The standard build below does not include those shortcuts.
To reuse a preserved build, skip the build step and pass `--menubar-app` and
`--safety-launcher` with their paths to `apply`.

Press **Stop & Disconnect**, quit the menu bar app, then:

```sh
pitpat services-stop
launchctl bootout gui/$(id -u)/com.gberfield.pitpat.bridge
launchctl bootout gui/$(id -u)/com.gberfield.pitpat.safety
uv run --frozen python scripts/install-macos.py rollback --manifest ~/.local/state/pitpat/install-macos.json
```

**Check for a restored standalone helper before continuing.** If rollback
restored `~/Applications/PitPat Safety.app`, installing the nested helper
would leave two apps with the same bundle identifier. Planning and applying
both refuse to proceed. Keep the restored app and all manifests. If you
intend to undo that earlier install too, run the rollback command above
with its matching earlier manifest. Repeat from newest to oldest until the
standalone helper is absent. If you cannot identify the matching manifest
or rollback reports drift, stop and preserve the files for inspection.

Once the standalone helper is absent, archive the current manifest under
an unused name. Stop if the move fails or the original is still present.

```sh
mv -n ~/.local/state/pitpat/install-macos.json ~/.local/state/pitpat/install-macos.rolled-back-$(date +%Y%m%d-%H%M%S).json
```

Then install the new build. Run the bootstrap commands only after a successful
apply.

```sh
scripts/build-menubar.sh
uv run --frozen python scripts/install-macos.py apply --manifest ~/.local/state/pitpat/install-macos.json
```

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.gberfield.pitpat.safety.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.gberfield.pitpat.bridge.plist
```

Rollback keeps the manifest file, and `apply` refuses to overwrite one, so it has
to be moved aside. Each install re-signs the apps ad hoc, so macOS may ask for
Bluetooth permission again.

## Troubleshooting

Read Stop requests/results, fault/recovery events and reports through 15 seconds after Stop with `tail -n 200 ~/Library/Logs/PitPat/safety.log` (JSON, UTC timestamps).
For hotkey outcomes, run `log show --last 1h --predicate 'subsystem == "com.gberfield.pitpat.menubar" AND category == "SafetyStop"'`.
Safety logging is best effort: each line is flushed by a background writer; a blocked/full or failed sink can lose lines without delaying Stop.

| Symptom | Cause and fix |
| --- | --- |
| **Application unavailable** that doesn't clear | The bridge isn't running. Read the red message in the popover and `~/Library/Logs/PitPat/bridge.log`. Check that the agents are loaded with `launchctl print gui/$(id -u)/com.gberfield.pitpat.bridge`; if not, run the two `launchctl bootstrap` lines under Reinstalling. Menu bar builds before November 4, 2026 don't start the services; use `pitpat controls` or reinstall. |
| **Application unavailable** with `launchctl 113` | macOS did not load the named LaunchAgent (`com.gberfield.pitpat.safety` or `com.gberfield.pitpat.bridge`), often because it was toggled off under System Settings → General → Login Items & Extensions → **Allow in the Background** (shown as `disallowed` in `sfltool dumpbtm`). Turn **PitPat Safety** back on, then quit and reopen **PitPat**. If the agent still isn't loaded, run the `launchctl bootstrap` lines under Reinstalling. |
| `safety.log` says "Another PitPat bridge is already running" | Another safety process holds the lock. `launchctl list \| grep pitpat` shows it as `application.com.gberfield.pitpat.safety…` if it was opened as an app. Builds before November 4, 2026 ran a second copy when **PitPat Safety** was opened from Spotlight or Finder; newer builds open the menu bar app instead. Use the physical stop if the belt is moving, then stop that process with `kill -TERM PID`. |
| **Stop unconfirmed** | Use the physical stop control first. Then read the popover and the logs. |
| Connected but **No motion controller**, with "Require healthy stopped connection and recording readiness" and **Continue record** / **New record** greyed out | A walk was still open when the bridge last stopped, so it is held as an interrupted record and the bridge withholds recording readiness. Press **Claim control to resolve record**, choose **Continue record** or **New record**, then **Take control while stopped**. Builds before November 6, 2026 only offered the claim after a safety fault; there, use the dashboard's **Recover Stop control** and its continuity choice, then Stop & Disconnect and Connect again from the tray. |
| Fault or recovery after `pitpat stop` with nothing connected | Expected: a Stop with no treadmill cannot be confirmed. Run `pitpat services-stop`, then `pitpat controls`. |
| Bluetooth settings list Python or a terminal | The foreground commands run outside the app, so macOS credits whatever started them. For the installed services it should list **PitPat Safety**. If not, check that the nested helper’s `Contents/MacOS/pitpat-safety` is a Mach-O binary with `file`, then reinstall. |
| Bluetooth was refused | Turn **PitPat Safety** on under System Settings → Privacy & Security → Bluetooth. |
| Rollback says a service is running or loaded | Follow its message. It checks the real launchd labels, even with `--home`. |
| `Socket path too long` | macOS limits socket paths to 104 bytes. Use a shorter `--runtime-dir`. |
| `open -b` or `pitpat://` fails for an install under `/private/tmp` | LaunchServices does not register apps there. Use `~/Applications`. |

## Why the Swift launcher exists

macOS credits Bluetooth use to a process's *responsible process*. The first
`PitPat Safety.app` used a shell script that `exec`'d Python, so the process macOS
saw was Python, and the permission went to `python3.14`. That grant covered
anything run with that interpreter.

The launcher starts the script as a child instead, so the signed app stays
responsible. It forwards SIGTERM and exits the way the child did. A launcher
started from a terminal inherits the terminal's responsibility; only launchd makes
it responsible for itself. So check attribution under launchd:

```sh
/usr/bin/python3 -c "import ctypes,sys;print(ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid(int(sys.argv[1])))" PID
```

Pass the Python safety process's PID. The result should be the launcher's PID.

The launcher runs the safety process only when launchd starts it. Opened as an app
(Spotlight, Finder or the Dock), it opens the menu bar app instead. Otherwise it
would run a second safety process that launchd doesn't track, which the menu bar
app can't stop and which blocks the real service's lock. It tells the two apart by
`XPC_SERVICE_NAME`: the service name under launchd, `application.…` from
LaunchServices.

## Testing on a Mac

- Automated work uses `--simulate` only. Physical tests need the owner's go-ahead,
  and the crash and freeze tests need an empty belt.
- The launcher tests in `tests/test_macos_launcher.py` skip until
  `scripts/build-menubar.sh` has run.
- The menu bar app starts the real services when it opens and stops them when it
  quits, unless
  `PITPAT_RUNTIME_DIR`, `PITPAT_RUNTIME_ROOT` or `PITPAT_NO_SERVICE_START` is set.
- `SimulatorTests` are opt-in: set `PITPAT_SIMULATOR_RUNTIME` and
  `PITPAT_SIMULATOR_BRIDGE_PID`. `PITPAT_RUNTIME_DIR` points the app at a runtime
  folder, passed with `open --env`.
- With a throwaway install, copy the plists and add
  `--simulate --runtime-dir R --state-dir S`. Keep `R` short, and use a different
  label if the real services are loaded.
- The freeze and resume tests in `test_safety_processes` occasionally flake on
  Ubuntu runners. Rerun before investigating.

## Repository notes

- This is a fork. Pass `--repo Gberfield/PitPat-WebBT` to every `gh` command so
  nothing goes to upstream.
- `main` has no required checks, so GitHub's auto-merge may not wait for CI. Check
  CI before merging.
