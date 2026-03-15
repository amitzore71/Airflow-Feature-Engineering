from src.config import CONTRACT_PATH
from src.contracts import load_contract


def test_load_contract_success():
    contract = load_contract(CONTRACT_PATH)
    assert contract.feature_set_name == "recommendation_features"
    assert contract.version == "v1"
    assert "user_click_rate_1h" in contract.columns
    assert contract.publish_policy.canary_percent == 0.1
