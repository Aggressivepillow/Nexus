# Running Nexus's checks on the owner's own machines

Owner request, 2026-12-31: make the code private and run the checks on their own machines, so a private repository costs
nothing in GitHub Actions. **Status: prepared, nothing connected.** The repository is still public.

## The rule that comes first

Never connect an own machine while this repository is public. A stranger's pull request could run code on it. The setup
scripts ask GitHub without signing in and stop unless it answers "not found". They ask only when they start, so remove both
runners before ever making the repository public again.

## Who runs what

| Jobs | Machine | Setup |
| --- | --- | --- |
| Windows tests, installer build | A separate Hyper-V virtual machine on the owner's PC (8 processors, 16 GB, 150 GB disk) | `scripts/runners/windows/` |
| Linux tests, small helper jobs | A container on the owner's Linux server (2 processors, 2.5 GB, no host access) | `scripts/runners/linux/` |

The virtual machine is not optional: `verify_rename.py` and `verify-install.ps1` install and remove Nexus for the current
user and delete its data folders. On the PC itself that would delete the owner's real Nexus data.

`tests.yml` and `windows.yml` read two repository variables, `WINDOWS_RUNNER` and `LINUX_RUNNER`. Unset, GitHub's
machines are used as before. To switch, set them to `nexus-windows` and `nexus-linux`; to go back, delete them.

Tried on 2026-12-31: the full Linux suite passed in the runner image on the owner's server in 9 minutes, using 1.9 GB of memory
at most, and the runner refused to start because the repository is public. The Windows scripts were checked for syntax only.
Added after that try and not built yet: `gh` in the image, which `publish` needs, and the restart after a server reboot.

## Fewer runs

From 2026-12-23 to 2026-12-29 there were 231 test runs (69 of them pushes to `main` that repeated the pull request's
tests) and 65 build runs. Now the Windows tests run for pull requests that change more than documentation, and by hand. The Linux
suite still runs every time, and `windows.yml` still runs the full Windows suite before every release.

One virtual machine runs one job at a time, so the three Windows shards run one after another.

## Virtual machine

1. On the PC: turn on Hyper-V, download the Windows Server 2025 ISO from Microsoft's Evaluation Center (180 days; longer
   use needs a licence), then run `1-new-vm.ps1`.
2. Install Windows Server 2025 Standard with Desktop Experience. Inside it run `2-prepare-guest.ps1`. Set up automatic
   sign-in with Microsoft's Autologon, because the checks need a signed-in user.
3. Make a Hyper-V checkpoint called `clean`, to go back to if a failed check leaves something behind.
4. After the repository is private: `3-connect.ps1` inside the virtual machine.
5. On the PC: `pause-while-playing.ps1` as a scheduled task with highest privileges.

A job that is running when a game starts may fail and need "Re-run failed jobs". GitHub drops a job that has waited 24 hours.

## Before the repository can go private

Each of these breaks something if skipped. The publishing job (1 and 2) is built but has only run against a stand-in for GitHub.

1. **Updates.** Installed copies ask `Aggressivepillow/Nexus` for the latest release. Plan: rename the code repository,
   then create a new public `Nexus` with only a README, the releases and one publishing workflow. The address stays the same,
   so no special last version is needed. GitHub's own forwarding from the old name stops once the name is used again.
2. **Who uploads.** `self_update.offer` accepts an installer only when `github-actions[bot]` uploaded it. A build that uploads
   with the owner's token is refused by every installed copy. So `scripts/hand-over-release.sh` puts the installer in a draft release of
   the public repository and starts `publish.yml` there, which checks the SHA-256 and uploads the file again as the robot.
   Everything in `public-page/` is the content of that public repository. In the code repository, set the variable `RELEASE_REPOSITORY`
   (`owner/name`) and the secret `RELEASE_TOKEN`: a fine-grained token of the owner, for the public repository only, with
   Contents and Actions set to read and write. Without the variable, releases go to the code repository as before.
3. **Old installers.** `verify_rename.py` downloads 0.9.36 and 0.9.43. Publish those and the newest version in the new
   repository first, each with `scripts/hand-over-release.sh`. An older version never becomes the one that Nexus offers.
4. **The 0.8.0 build.** `windows.yml` downloads the artifact of run 49207924014, which expires 2027-03-14. Keep its
   installer, `build-info.json` and `artifact-manifest.json` as a release file instead; `historical_installer.py` checks them.
5. **Storage.** A build artifact is about 507 MB and GitHub Free includes 500 MB for private repositories. Without a payment
   method, going over blocks use. With `RELEASE_REPOSITORY` set, `windows.yml` keeps only the installer files (about 206 MB) for
   one day. The existing artifacts must be deleted before the switch. That can't be undone, so ask the owner first.

## The switch, in order

1. Finish the list above and release once from the still-public setup.
2. Rename the code repository. Create the public `Nexus`, publish through the new workflow, and check that an older installed
   copy finds, downloads and installs the newest version. Until this passes, go no further.
3. With the owner's yes: delete old artifacts and make the code private. Copies and forks made earlier stay public, and stars are lost.
4. Connect both machines, set the two variables, and run both workflows by hand.
