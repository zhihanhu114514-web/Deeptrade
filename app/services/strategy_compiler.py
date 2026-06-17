from __future__ import annotations

import re

from app.models.schemas import (
    MarketSnapshot,
    PortfolioSnapshot,
    Side,
    StrategyCompileResponse,
    StrategyDsl,
    StrategyGenerationMode,
    StrategyInputClarity,
    StrategyTranslationSource,
    StrategyType,
    StrategyValidationResult,
    TradeSignal,
)


class StrategyIntentAnalyzer:
    def classify(self, natural_language: str) -> StrategyInputClarity:
        has_symbol = bool(re.search(r"\b[A-Z]{2,5}\b", natural_language.upper()))
        has_windows = len(re.findall(r"(\d+)\s*(?:日|天|day|days|MA|均线)", natural_language, flags=re.IGNORECASE)) >= 2
        has_rule_keyword = any(keyword in natural_language for keyword in ["上穿", "下穿", "均线", "MA", "RSI", "突破"])
        return StrategyInputClarity.CLEAR if has_symbol and has_windows and has_rule_keyword else StrategyInputClarity.VAGUE


class StrategyTranslator:
    def translate_clear(self, natural_language: str) -> StrategyDsl:
        symbol = self._extract_symbol(natural_language)
        fast_window, slow_window = self._extract_windows(natural_language)
        side = Side.SELL if any(token in natural_language for token in ["卖出", "做空", "short", "SELL"]) else Side.BUY
        return StrategyDsl(
            strategy_type=StrategyType.MA_CROSSOVER,
            symbol=symbol,
            fast_window=fast_window,
            slow_window=slow_window,
            side=side,
            confidence=0.78,
            max_order_value_ratio=self._extract_max_order_ratio(natural_language),
            source_text=natural_language,
            translation_source=StrategyTranslationSource.RULE_BASED_TRANSLATOR,
            generation_mode=StrategyGenerationMode.TRANSLATE_EXPLICIT_RULES,
            rationale="User provided explicit MA windows and symbol; translator mapped the rules into Strategy DSL.",
        )

    def design_from_vague_idea(self, natural_language: str) -> tuple[StrategyDsl, list[str], list[str], list[str]]:
        symbol = self._infer_symbol_for_vague_input(natural_language)
        max_order_ratio = 0.05 if any(token in natural_language for token in ["稳健", "保守", "低风险", "少亏"]) else 0.08
        confidence = 0.66 if max_order_ratio <= 0.05 else 0.70
        assumptions = [
            "用户没有给出完整可执行规则，因此系统选择当前支持的 MA20/MA60 趋势跟踪模板。",
            f"系统将交易标的推断为 {symbol}；如果不符合用户意图，应由用户修改或重新描述。",
            f"单次订单资金占比被设置为 {max_order_ratio:.0%}，用于限制模糊策略带来的不确定性。",
        ]
        risk_notes = [
            "模糊输入生成的策略必须经过 DSL Validator、确定性信号引擎和交易前风控，不能直接下单。",
            "均线趋势策略在震荡行情中可能频繁产生错误信号。",
            "该策略只是候选策略，真实交易前应补充回测和人工确认。",
        ]
        questions = [
            "你希望交易哪个具体标的或资产池？",
            "你能接受的最大回撤或单笔亏损是多少？",
            "策略更偏短线、中线还是长期趋势？",
        ]
        dsl = StrategyDsl(
            strategy_type=StrategyType.MA_CROSSOVER,
            symbol=symbol,
            fast_window=20,
            slow_window=60,
            side=Side.BUY,
            confidence=confidence,
            max_order_value_ratio=max_order_ratio,
            source_text=natural_language,
            translation_source=StrategyTranslationSource.LLM_TRANSLATOR,
            generation_mode=StrategyGenerationMode.DESIGN_FROM_INVESTMENT_IDEA,
            rationale="Input is vague, so the LLM strategy designer selected a conservative MA20/MA60 trend-following template within the supported DSL capability boundary.",
        )
        return dsl, assumptions, risk_notes, questions

    def _extract_symbol(self, text: str) -> str:
        candidates = re.findall(r"\b[A-Z]{2,5}\b", text.upper())
        ignored = {"MA", "RSI", "ETF", "BUY", "SELL"}
        return next((candidate for candidate in candidates if candidate not in ignored), "AAPL")

    def _infer_symbol_for_vague_input(self, text: str) -> str:
        upper_text = text.upper()
        explicit_symbol = self._extract_symbol(upper_text)
        if explicit_symbol != "AAPL":
            return explicit_symbol
        if any(token in text for token in ["科技", "纳指", "成长", "AI", "人工智能", "芯片"]):
            return "QQQ"
        if any(token in text for token in ["大盘", "稳健", "保守", "指数", "ETF"]):
            return "SPY"
        return "AAPL"

    def _extract_windows(self, text: str) -> tuple[int, int]:
        numbers = [int(value) for value in re.findall(r"(\d+)\s*(?:日|天|day|days|MA|均线)", text, flags=re.IGNORECASE)]
        if len(numbers) >= 2:
            return tuple(sorted(numbers[:2]))  # type: ignore[return-value]
        return 20, 60

    def _extract_max_order_ratio(self, text: str) -> float:
        for value in re.findall(r"(\d+(?:\.\d+)?)\s*%", text):
            ratio = float(value) / 100
            if 0 < ratio <= 1:
                return ratio
        return 0.10


class StrategyDslValidator:
    supported_ma_windows = {(20, 60)}

    def validate(self, dsl: StrategyDsl) -> StrategyValidationResult:
        errors: list[str] = []
        if dsl.strategy_type != StrategyType.MA_CROSSOVER:
            errors.append("only MA_CROSSOVER strategy is supported")
        if dsl.fast_window >= dsl.slow_window:
            errors.append("fast_window must be smaller than slow_window")
        if (dsl.fast_window, dsl.slow_window) not in self.supported_ma_windows:
            errors.append("current deterministic signal engine only supports MA20/MA60 crossover")
        if not dsl.symbol.isalpha():
            errors.append("symbol must contain letters only")
        return StrategyValidationResult(valid=not errors, errors=errors)


class DeterministicSignalEngine:
    def generate(self, dsl: StrategyDsl, validation: StrategyValidationResult, market: MarketSnapshot, portfolio: PortfolioSnapshot) -> TradeSignal | None:
        if not validation.valid:
            return None
        should_emit = market.ma20 > market.ma60 if dsl.side == Side.BUY else market.ma20 < market.ma60
        if not should_emit:
            return None
        quantity = self._determine_quantity(dsl, market, portfolio)
        if quantity <= 0:
            return None
        relation = "MA20 above MA60" if market.ma20 > market.ma60 else "MA20 below MA60"
        return TradeSignal(
            symbol=dsl.symbol,
            side=dsl.side,
            signal_type=f"DSL_{dsl.strategy_type}",
            confidence=dsl.confidence,
            suggested_quantity=quantity,
            reason=f"Deterministic signal engine emitted {dsl.side} because {relation}; source strategy={dsl.strategy_id}",
        )

    def _determine_quantity(self, dsl: StrategyDsl, market: MarketSnapshot, portfolio: PortfolioSnapshot) -> int:
        if dsl.side == Side.SELL:
            position = portfolio.positions.get(dsl.symbol)
            return position.quantity if position else 0
        order_budget = portfolio.total_equity * dsl.max_order_value_ratio
        return int(min(order_budget, portfolio.cash) // market.last_price)


class NaturalLanguageStrategyCompiler:
    def __init__(self) -> None:
        self.intent_analyzer = StrategyIntentAnalyzer()
        self.translator = StrategyTranslator()
        self.validator = StrategyDslValidator()
        self.signal_engine = DeterministicSignalEngine()

    def compile(self, natural_language: str, market: MarketSnapshot, portfolio: PortfolioSnapshot) -> StrategyCompileResponse:
        clarity = self.intent_analyzer.classify(natural_language)
        assumptions: list[str] = []
        risk_notes: list[str] = []
        clarification_questions: list[str] = []

        if clarity == StrategyInputClarity.CLEAR:
            dsl = self.translator.translate_clear(natural_language)
        else:
            dsl, assumptions, risk_notes, clarification_questions = self.translator.design_from_vague_idea(natural_language)

        validation = self.validator.validate(dsl)
        signal = self.signal_engine.generate(dsl, validation, market, portfolio)
        if not validation.valid:
            message = "strategy DSL validation failed; no signal generated"
        elif signal:
            message = "clear strategy translated and deterministic signal generated" if clarity == StrategyInputClarity.CLEAR else "vague idea converted into candidate strategy DSL and deterministic signal generated"
        else:
            message = "strategy compiled, but market conditions did not trigger a signal"
        return StrategyCompileResponse(
            dsl=dsl,
            validation=validation,
            signal=signal,
            message=message,
            input_clarity=clarity,
            assumptions=assumptions,
            risk_notes=risk_notes,
            clarification_questions=clarification_questions,
        )
