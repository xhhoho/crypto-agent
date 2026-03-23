"""Global test fixtures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from config import ExchangeConfig


@pytest.fixture
def mock_config():
    """ExchangeConfig with fake credentials — never hits a real exchange."""
    return ExchangeConfig(
        exchange="kucoin",
        api_key="test_key",
        api_secret="test_secret",
        passphrase="test_pass",
        futures_api_key="test_fkey",
        futures_api_secret="test_fsecret",
        futures_passphrase="test_fpass",
    )
