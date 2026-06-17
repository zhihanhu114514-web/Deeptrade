from app.models.schemas import MarketSnapshot, PortfolioSnapshot, StrategyGenerationMode, StrategyInputClarity
from app.services.strategy_compiler import NaturalLanguageStrategyCompiler


def test_natural_language_strategy_compiles_to_dsl_and_signal() -> None:
    compiler = NaturalLanguageStrategyCompiler()
    market = MarketSnapshot(symbol="AAPL", last_price=200, daily_change=0.01, volatility_20d=0.2, ma20=205, ma60=190)
    portfolio = PortfolioSnapshot(cash=100_000, total_equity=100_000)

    result = compiler.compile("当 AAPL 的 20 日均线上穿 60 日均线时买入，单次买入不超过资金 10%。", market, portfolio)

    assert result.validation.valid
    assert result.dsl.symbol == "AAPL"
    assert result.input_clarity == StrategyInputClarity.CLEAR
    assert result.dsl.generation_mode == StrategyGenerationMode.TRANSLATE_EXPLICIT_RULES
    assert result.signal is not None
    assert result.signal.suggested_quantity == 50


def test_strategy_validator_rejects_unsupported_ma_windows() -> None:
    compiler = NaturalLanguageStrategyCompiler()
    market = MarketSnapshot(symbol="AAPL", last_price=200, daily_change=0.01, volatility_20d=0.2, ma20=205, ma60=190)
    portfolio = PortfolioSnapshot(cash=100_000, total_equity=100_000)

    result = compiler.compile("当 AAPL 的 5 日均线上穿 20 日均线时买入。", market, portfolio)

    assert not result.validation.valid
    assert result.signal is None


def test_vague_investment_idea_generates_candidate_strategy_dsl() -> None:
    compiler = NaturalLanguageStrategyCompiler()
    market = MarketSnapshot(symbol="QQQ", last_price=500, daily_change=0.01, volatility_20d=0.18, ma20=510, ma60=480)
    portfolio = PortfolioSnapshot(cash=100_000, total_equity=100_000)

    result = compiler.compile("我想要一个比较稳健的科技股趋势策略，尽量不要太激进。", market, portfolio)

    assert result.input_clarity == StrategyInputClarity.VAGUE
    assert result.dsl.generation_mode == StrategyGenerationMode.DESIGN_FROM_INVESTMENT_IDEA
    assert result.dsl.symbol == "QQQ"
    assert result.dsl.max_order_value_ratio == 0.05
    assert result.validation.valid
    assert result.signal is not None
    assert result.assumptions
    assert result.risk_notes
    assert result.clarification_questions
