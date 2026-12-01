"""Check support-policy claims using deterministic text rules."""

import argparse
import json
import re
from typing import Literal, TypedDict


Verdict = Literal[
    "SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "NOT_IN_REFERENCE"
]
Overall = Literal["GROUNDED", "PARTIAL", "UNGROUNDED"]


class ClaimResult(TypedDict):
    claim: str
    verdict: Verdict
    evidence: str | None
    reason: str


class CheckResult(TypedDict):
    overall: Overall
    claims: list[ClaimResult]
    potentially_missing_conditions: list[str]


# Candidate sentences must share at least this fraction of the smaller keyword set.
KEYWORD_OVERLAP_THRESHOLD = 0.5
STOP_WORDS = set("a an the is are be was were to of for it you your".split())
NEGATIONS = {"not", "no", "never", "non"}
QUALIFIERS = {
    "if", "unless", "except", "only", "or", "provided", "assuming",
    "however", "otherwise", "although", "without",
}
NUMBER = re.compile(r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?")
TOKEN = re.compile(rf"{NUMBER.pattern}|[^\W\d_]+|[^\w\s.,!?]")
CONDITION = re.compile(r"\b(?:must|required|only if|unless|provided that)\b")


def _sentences(text: str, split_semicolons: bool = False) -> list[str]:
    """Keep sentence punctuation and optionally split answer claims at semicolons."""
    separator = r"(?<=[.!?])\s+" + (r"|;" if split_semicolons else "")
    return [part.strip() for part in re.split(separator, text) if part.strip()]


def _tokens(text: str) -> tuple[str, ...]:
    """Normalize surface forms while preserving word order and units."""
    text = text.casefold().replace("’", "'")
    text = re.sub(r"\b(can't|cannot)\b", "can not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"n't\b", " not", text)
    text = re.sub(r"\bnon[-‑]\s*", "non ", text)
    text = re.sub(
        r"\b(?:you (?:can|may) get a refund|refunds are (?:allowed|permitted))\b",
        "refunds are allowed",
        text,
    )
    # Strip plural suffixes only from known policy nouns and time units.
    text = re.sub(r"\b(refund|subscription|day|hour|week|month|year)s\b", r"\1", text)
    text = re.sub(r"\b(subscription can (?:not )?be )cancelled\b", r"\1canceled", text)
    # An omitted object can refer to the subscription. Keep explicit objects intact.
    text = re.sub(
        r"^you can (not )?cancel(?=\s*[.!]?$|\s+(?:anytime|at|within|before|after)\b)",
        r"subscription can \1be canceled",
        text,
    )
    text = re.sub(r"\brefund are (?=(?:not )?given\b)", "refund is ", text)
    text = re.sub(r"^you will (not )?get a refund\b", r"refund is \1given", text)
    text = re.sub(r"\bfor (?:the|a) partial month\b", "for partial month", text)
    text = re.sub(r"\b(?:too|as well)(?=\s*[.!]?\s*$)", "", text)
    tokens = []
    for token in TOKEN.findall(text):
        if NUMBER.fullmatch(token):
            token = token.replace(",", "").removeprefix("+")
            if "." in token:
                token = token.rstrip("0").rstrip(".")
        tokens.append("%" if token == "percent" else token)
    return tuple(tokens)


def _keywords(tokens: tuple[str, ...]) -> set[str]:
    """Keep topic words and exclude numbers, punctuation and negation."""
    return {word for word in tokens if word.isalpha()} - STOP_WORDS - NEGATIONS


def _conflict(claim: tuple[str, ...], rule: tuple[str, ...]) -> str | None:
    """Find a single clear difference in wording that otherwise matches."""
    # Only compare numeric values in the same position, with units and context intact.
    claim_numbers = [i for i, token in enumerate(claim) if NUMBER.fullmatch(token)]
    rule_numbers = [i for i, token in enumerate(rule) if NUMBER.fullmatch(token)]
    if claim_numbers == rule_numbers and len(claim_numbers) == 1:
        i = claim_numbers[0]
        if (
            not NEGATIONS.intersection(claim + rule)
            and claim[:i] == rule[:i]
            and claim[i + 1:] == rule[i + 1:]
            and claim[i] != rule[i]
        ):
            return f"The same rule gives {rule[i]} where the claim gives {claim[i]}."

    # A simple polarity flip keeps the rest of the statement identical.
    scope_words = QUALIFIERS | {"and", "but", "more", "less", "all", "any"}
    if scope_words.intersection(claim + rule):
        return None
    for negative, positive in ((claim, rule), (rule, claim)):
        plain = tuple(token for token in negative if token not in NEGATIONS)
        if len(negative) - len(plain) == 1 and plain == positive:
            if "non" in negative:
                prefix = negative.index("non")
                if prefix == 0 or negative[prefix - 1] not in {"is", "are", "be", "was", "were"}:
                    continue
            return "The policy and the claim have opposite negation."
    return None


def _remaining_part(
    claim: tuple[str, ...], rule: tuple[str, ...]
) -> tuple[str, ...]:
    """Get the remaining words after matching one end of a compound claim."""
    size = len(rule)
    if not size or len(claim) <= size + 1 or QUALIFIERS.intersection(claim):
        return ()
    if claim[:size] == rule and claim[size] in {"and", "but"}:
        return claim[size + 1:]
    if claim[-size:] == rule and claim[-size - 1] in {"and", "but"}:
        return claim[:-size - 1]
    return ()


def _check_claim(claim: str, rules: list[tuple[str, tuple[str, ...]]]) -> ClaimResult:
    """Return the strongest clear verdict and its original policy sentence."""
    tokens = _tokens(claim)
    keywords = _keywords(tokens)
    known_statements = {rule_tokens for _, rule_tokens in rules}
    match = partial = contradiction = compound_match = None
    if not claim.endswith("?") and keywords:
        for sentence, rule_tokens in rules:
            rule_keywords = _keywords(rule_tokens)
            smaller = min(len(keywords), len(rule_keywords))
            if not smaller or len(keywords & rule_keywords) / smaller < KEYWORD_OVERLAP_THRESHOLD:
                continue
            if tokens == rule_tokens:
                match = match or sentence
            elif reason := _conflict(tokens, rule_tokens):
                contradiction = contradiction or (sentence, reason)
            elif remaining := _remaining_part(tokens, rule_tokens):
                partial = partial or sentence
                if remaining in known_statements:
                    compound_match = compound_match or sentence

    result: ClaimResult = {
        "claim": claim, "verdict": "NOT_IN_REFERENCE", "evidence": None,
        "reason": "No policy sentence establishes this claim.",
    }
    if match and contradiction:
        result["reason"] = "Policy sentences give conflicting evidence for this claim."
    elif match:
        result.update(verdict="SUPPORTED", evidence=match,
                      reason="The policy states the same claim.")
    elif contradiction:
        sentence, reason = contradiction
        result.update(verdict="CONTRADICTED", evidence=sentence, reason=reason)
    elif compound_match:
        result.update(verdict="SUPPORTED", evidence=compound_match,
                      reason="Both parts have matching policy sentences. The evidence shows one.")
    elif partial:
        result.update(verdict="PARTIALLY_SUPPORTED", evidence=partial,
                      reason="The policy establishes one part of this sentence.")
    return result


def check(reference: str, answer: str) -> CheckResult:
    """Check an answer against a reference. Blank inputs raise ValueError."""
    if not reference.strip():
        raise ValueError("Reference must not be empty.")
    if not answer.strip():
        raise ValueError("Answer must not be empty.")

    claim_texts = _sentences(answer, True)
    if not claim_texts:
        raise ValueError("Answer must contain at least one claim.")
    rules = [(sentence, _tokens(sentence)) for sentence in _sentences(reference)
             if not sentence.endswith("?")]
    claims = [_check_claim(claim, rules) for claim in claim_texts]
    verdicts = {claim["verdict"] for claim in claims}
    overall: Overall = "UNGROUNDED"
    if verdicts == {"SUPPORTED"}:
        overall = "GROUNDED"
    elif verdicts & {"SUPPORTED", "PARTIALLY_SUPPORTED"}:
        overall = "PARTIAL"
    answer_tokens = [_tokens(claim) for claim in claim_texts]
    potentially_missing = [
        sentence for sentence, tokens in rules
        if CONDITION.search(sentence.casefold()) and not any(
            words == tokens or _remaining_part(words, tokens) for words in answer_tokens
        )
    ]
    return {
        "overall": overall,
        "claims": claims,
        "potentially_missing_conditions": potentially_missing,
    }


def main() -> None:
    """Print the three examples or check a pair of command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", help="Policy text")
    parser.add_argument("--answer", help="Answer to check")
    args = parser.parse_args()

    if args.reference is None and args.answer is None:
        from examples import EXAMPLES

        for name, reference, answer in EXAMPLES:
            print(f"\n{name}\nPolicy: {reference}\nAnswer: {answer}")
            print(json.dumps(check(reference, answer), indent=2))
        return
    if args.reference is None or args.answer is None:
        parser.error("--reference and --answer must be supplied together.")
    try:
        result = check(args.reference, args.answer)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
