# Grounded or Not

Checks whether an AI support answer is grounded in a supplied policy. Each
claim gets a verdict, a reason, and the original policy sentence when evidence
is available. The checker uses Python 3.10+ and the standard library.

## Run it

```sh
python checker.py
python checker.py --reference "Shipping fees are not refunded." --answer "Shipping fees are refunded."
python -m unittest -v
```

The first command shows three examples. The second prints JSON for one answer.
Python callers can use `from checker import check` and
`check(reference, answer)`. Blank inputs raise `ValueError`. The CLI prints
the error to stderr and exits with status 2.

## How it works

1. Read each answer sentence or semicolon-delimited statement as one claim.
   Keep the original reference sentences for evidence.
2. Normalize case, contractions, selected word endings, and quantity formats
   on both sides. A few phrase rules align active and passive wording for
   subscription cancellation and refunds while preserving negation and units.
3. Screen candidate sentences using `KEYWORD_OVERLAP_THRESHOLD = 0.5` in
   `checker.py`. At least half the keywords in the smaller set must appear in
   both. Lower values admit more candidates. The verdict still requires a
   wording match, a backed part of a compound claim, or a clear conflict.
4. An equivalent statement is `SUPPORTED`. A compound claim with one backed
   part and no match for the remainder is `PARTIALLY_SUPPORTED`. A simple
   negation flip or a single different number in the same rule is
   `CONTRADICTED`. The numeric comparison keeps context and units fixed, so
   a request deadline and a processing time count as different rules.
   Unclear or absent evidence gives `NOT_IN_REFERENCE`.
5. All supported claims give `GROUNDED`. No supported or partially supported
   claims gives `UNGROUNDED`. Other combinations give `PARTIAL`.

`potentially_missing_conditions` lists policy sentences with wording such as
“must” or “only if” that the checker could not find in the answer. These hints
leave the verdict unchanged because the customer's question is unavailable.

## Limitations

Word-form normalization covers a small set of policy terms. Other paraphrases
can fall outside the matching rules, including "within a month" versus
"within 30 days." The checker can also miss pronouns, multi-part rules, and
conditions expressed indirectly. Punctuation-based splitting can mistake an
abbreviation for a sentence ending. Quantity comparison handles one written
number per matching rule. Unit conversion, ranges, and complex negation need
additional rules. For a compound claim backed by two sentences, the evidence
field shows one sentence.

One improvement would be to recognize common policy sentence patterns and
extract their action, deadline, and condition so equivalent wording can match
while keeping those fields distinct.
