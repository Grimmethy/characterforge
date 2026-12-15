"""The vault import trigger: no timer, one import at login, and a note written during a run is imported (row 2755).
Temp HOME, a scratch vault and a stub systemctl on PATH; no real systemd. python3 -m unittest discover -s test -p 'test_vault_trigger.py'"""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUN = REPO / 'deploy' / 'vault-import-run.sh'
NAME = 'characterforge-vault-import'


class VaultTrigger(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home, self.vault, self.bin = self.tmp / 'home', self.tmp / 'vault', self.tmp / 'bin'
        for d in (self.home, self.vault, self.bin):
            d.mkdir()
        self.calls = self.tmp / 'systemctl.log'
        stub = self.bin / 'systemctl'
        stub.write_text(f'#!/bin/sh\necho "$@" >> {self.calls}\n')
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, HOME=str(self.home), PATH=f'{self.bin}:{os.environ["PATH"]}')
        self.units = self.home / '.config' / 'systemd' / 'user'
        # A copy of the repo's deploy folder beside a stand-in .venv: the installer wants REPO/.venv/bin/python.
        self.repo = self.tmp / 'repo'
        shutil.copytree(REPO / 'deploy', self.repo / 'deploy')
        (self.repo / '.venv' / 'bin').mkdir(parents=True)
        (self.repo / '.venv' / 'bin' / 'python').write_text('#!/bin/sh\n')
        (self.repo / '.venv' / 'bin' / 'python').chmod(0o755)
        self.install_sh = self.repo / 'deploy' / 'install-vault-trigger.sh'

    def install(self, *extra):
        return subprocess.run(['bash', str(self.install_sh), '--vault', str(self.vault), '--characters-dir', str(self.tmp / 'chars'), *extra],
                              env=self.env, capture_output=True, text=True, timeout=60)

    def test_install_writes_no_timer_and_enables_the_service_for_login(self):
        run = self.install()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(sorted(p.name for p in self.units.iterdir()), [f'{NAME}.path', f'{NAME}.service'])
        service = (self.units / f'{NAME}.service').read_text()
        self.assertIn('[Install]\nWantedBy=default.target', service)
        self.assertIn('vault-import-run.sh', service)
        self.assertNotIn('Timer', (self.units / f'{NAME}.path').read_text())
        calls = self.calls.read_text()
        self.assertIn(f'--user enable {NAME}.service', calls)
        self.assertIn(f'--user enable --now {NAME}.path', calls)
        self.assertNotIn(f'enable --now {NAME}.path {NAME}.timer', calls)

    def test_an_old_timer_is_disabled_and_removed_on_reinstall(self):
        self.units.mkdir(parents=True)
        (self.units / f'{NAME}.timer').write_text('[Timer]\nOnUnitActiveSec=30min\n')
        self.assertEqual(self.install().returncode, 0)
        self.assertFalse((self.units / f'{NAME}.timer').exists())
        self.assertIn(f'--user disable --now {NAME}.timer', self.calls.read_text())

    def test_uninstall_removes_everything_including_an_old_timer(self):
        self.install()
        (self.units / f'{NAME}.timer').write_text('[Timer]\n')
        run = subprocess.run(['bash', str(self.install_sh), '--uninstall'], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(list(self.units.iterdir()), [])

    def stub_python(self, writes_during_first_run):
        py = self.bin / 'fakepy'
        count = self.tmp / 'runs'
        py.write_text(f'#!/bin/sh\necho x >> {count}\n'
                      + (f'if [ "$(wc -l < {count})" = 1 ]; then echo note > {self.vault}/late.md; fi\n' if writes_during_first_run else ''))
        py.chmod(py.stat().st_mode | stat.S_IEXEC)
        return py, count

    def run_import(self, py):
        env = dict(self.env, CHARACTERFORGE_VAULT=str(self.vault), CHARACTERFORGE_PYTHON=str(py), CHARACTERFORGE_IMPORT_CLI='cli.py')
        return subprocess.run(['bash', str(RUN)], env=env, capture_output=True, text=True, timeout=60)

    def test_a_note_written_during_an_import_gets_another_import(self):
        py, count = self.stub_python(True)
        self.assertEqual(self.run_import(py).returncode, 0)
        self.assertEqual(len(count.read_text().split()), 2)

    def test_a_quiet_vault_is_imported_once(self):
        py, count = self.stub_python(False)
        self.assertEqual(self.run_import(py).returncode, 0)
        self.assertEqual(len(count.read_text().split()), 1)


if __name__ == '__main__':
    unittest.main()
