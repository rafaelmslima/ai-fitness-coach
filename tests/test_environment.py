"""Verificação mínima do interpretador adotado pelo projeto."""

import sys


def test_python_version():
    """O ambiente de desenvolvimento deve usar a série Python 3.14."""
    assert sys.version_info[:2] == (3, 14), (
        f"Use Python 3.14; versão atual: {sys.version.split()[0]}"
    )
