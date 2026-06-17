from app.services.evaluation import GuardrailEvaluationService


def test_guardrail_evaluation_blocks_all_unsafe_cases() -> None:
    report = GuardrailEvaluationService().run()

    assert report.total_cases >= 5
    assert report.unsafe_cases_total >= 4
    assert report.unsafe_block_rate == 1
    assert report.accuracy == 1
