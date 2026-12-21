"""Pins what an automatic deploy does to local changes in the server's copy of the repo, today.

The deploy runs `git reset --hard` on the server's copy of the repo: edits, staged changes and local
commits are thrown away, untracked files and the nested config/ repo are not. These tests say so, so
a change to the deploy cannot alter that without a failing test. Real git, temporary repositories.
"""
import os

import homelab_common
from test_homelab_deploy import ANSIBLE_FAILURE, PLAYBOOK, Case, commit, git


def read(path):
    with open(path) as file:
        return file.read()


class Reset(Case):
    def test_an_edit_of_a_tracked_file_is_thrown_away(self):
        with open(f"{self.repo}/provision.yml", "w") as file:
            file.write("edited on the server")
        new = commit(self.github, "provision.yml", "v2", "new")
        self.assertEqual(self.go(), 0)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), new)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "v2")

    def test_a_staged_change_is_thrown_away(self):
        with open(f"{self.repo}/provision.yml", "w") as file:
            file.write("staged")
        git(self.repo, "add", "provision.yml")
        commit(self.github, "provision.yml", "v2", "new")
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "v2")
        self.assertEqual(git(self.repo, "status", "--porcelain", "--untracked-files=no"), "")

    def test_a_local_commit_that_is_not_on_main_is_dropped(self):
        commit(self.repo, "local.txt", "mine", "local only")
        new = commit(self.github, "provision.yml", "v2", "new")
        self.assertEqual(self.go(), 0)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), new)
        self.assertFalse(os.path.exists(f"{self.repo}/local.txt"))

    def test_an_untracked_file_stays(self):
        with open(f"{self.repo}/notes.txt", "w") as file:
            file.write("mine")
        commit(self.github, "provision.yml", "v2", "new")
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.repo}/notes.txt"), "mine")

    def test_uncommitted_changes_in_the_config_repo_stay_when_only_main_changes(self):
        with open(f"{self.config}/settings.yml", "w") as file:
            file.write("a: edited")
        commit(self.github, "provision.yml", "v2", "new")
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.config}/settings.yml"), "a: edited")

    def test_the_rollback_after_a_failed_deploy_also_throws_local_edits_away(self):
        old = git(self.repo, "rev-parse", "HEAD")
        commit(self.github, "provision.yml", "v2", "new")
        self.fake.answers[PLAYBOOK] = [(2, ANSIBLE_FAILURE), (0, "")]
        self.assertEqual(self.go(), 1)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), old)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "v1")
        self.assertTrue(self.said("Rolled back"))

    def test_nothing_new_leaves_a_dirty_file_alone(self):
        with open(f"{self.repo}/provision.yml", "w") as file:
            file.write("edited on the server")
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "edited on the server")

    def test_a_hold_leaves_a_dirty_file_alone(self):
        with open(f"{self.repo}/provision.yml", "w") as file:
            file.write("edited on the server")
        commit(self.github, "provision.yml", "v2", "new")
        homelab_common.State(self.state, self.repo).hold("a run from a branch")
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "edited on the server")

    def test_a_playbook_run_by_hand_leaves_a_dirty_file_alone(self):
        with open(f"{self.repo}/provision.yml", "w") as file:
            file.write("edited on the server")
        commit(self.github, "provision.yml", "v2", "new")
        self.fake.answers[("pgrep",)] = (0, "123")   # a playbook is running
        self.assertEqual(self.go(), 0)
        self.assertEqual(read(f"{self.repo}/provision.yml"), "edited on the server")
