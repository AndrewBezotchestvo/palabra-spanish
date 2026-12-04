import io
from pathlib import Path
import tarfile
from unittest.mock import patch
import pytest
from deployment import extract_release, switch


def test_rejects_archive_traversal(tmp_path):
    archive = tmp_path / 'evil.tar.gz'
    with tarfile.open(archive, 'w:gz') as package:
        info = tarfile.TarInfo('repo/../../escaped')
        info.size = 4
        package.addfile(info, io.BytesIO(b'evil'))
    output = tmp_path / 'output'
    output.mkdir()
    with pytest.raises(ValueError):
        extract_release(archive, output)
    assert not list(output.iterdir())


def test_failed_health_restores_previous_release():
    previous_process, candidate_process, restored_process = object(), object(), object()
    with patch('deployment.stop') as stop, patch('deployment.launch', side_effect=[candidate_process, restored_process]) as launch, patch('deployment.healthy', side_effect=[False, True]):
        process, accepted = switch(previous_process, Path('/old'), Path('/new'), 8080)
    assert process is restored_process and not accepted
    assert [call.args[0] for call in launch.call_args_list] == [Path('/new'), Path('/old')]
    assert [call.args[0] for call in stop.call_args_list] == [previous_process, candidate_process]
