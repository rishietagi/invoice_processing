# Interview Prep

Every interview question practised so far, with the model answer, why it works, and the traps to avoid.
Updated at the end of each phase. **Practise saying the model answers out loud in your own words. Don't memorise them.**

---

## Key terms (know these cold)

| Term | Meaning in one line |
|---|---|
| **AP (Accounts Payable)** | The team that checks and pays supplier invoices. |
| **PO (Purchase Order)** | The company's written approval to spend: what, how many, at what price, from whom. |
| **GRN (Goods Receipt Note)** | The warehouse's record of what actually arrived. *Not* a tax document. |
| **2-way match** | Invoice ↔ PO: were we billed for what we ordered, at the agreed price? (What we built.) |
| **3-way match** | Invoice ↔ PO ↔ GRN: also, did we actually receive it? Mainly for physical goods. |
| **Tolerance** | How far an invoice may differ from the PO before a human must look. Ours: overcharge > min(2%, ₹500) per line → Hold. |
| **Management by exception** | Automate the routine; people spend their time only on the exceptions. |
| **Fail closed** | When unsure or something breaks, the safe default is Hold, never Approve. |
| **Grounding** | Checking that a value the AI extracted actually appears in the document's text. |
| **"No PO, no pay"** | A real AP policy: an invoice that doesn't quote a PO isn't paid until someone authorises it. |
| **PO ledger** | A running record of how much of each PO line has been billed. Ours is append-only, like accounting. |
| **GSTIN** | India's 15-character GST registration number. One per state, with a built-in check digit. |
| **IFSC** | An 11-character Indian bank branch code (4 letters + "0" + 6 characters). |
| **Queue + worker** | Production pattern: jobs go into a queue, and an always-on worker processes them with retries. |

## One-liners to have ready
- "The AI reads and writes. The rules decide."
- "A human approves every invoice. They do it in advance, by writing the rules."
- "The AI is allowed to read, but nothing it reads is trusted until code has verified it."
- "The most dangerous invoice is the one that passes every other check." (bank-detail fraud)
- "The duplicate check and the PO ledger cover each other's blind spots."
- "A wrong Hold costs a reviewer two minutes. A wrong Approve costs real money. That asymmetry drives every design choice."

## Stories from the build (true, specific, and yours: use them)
Interviewers remember concrete stories more than principles. Each one below happened on 22 Dec 2026.

1. **The verification layer caught the AI on its first real invoice.**
   - The invoice printed CGST ₹5,369.40 and SGST ₹5,369.40 but no "total GST" line. Gemini *calculated* ₹10,738.80 and returned it as if printed, despite being told never to compute.
   - The grounding check (is every value actually in the PDF text?) flagged it.
   - Fix: a value that isn't printed is accepted only if code can prove it's derived from verified values, and it's labelled "derived, not printed".
   - *"I didn't just tell the AI not to calculate. I checked, and the check caught it."*
2. **The fallback was needed on day one.**
   - The best-looking model returned "503 high demand", another hung for minutes, and the primary we chose returned 503 during real runs.
   - Every time, the fallback model read the invoice, or the run would have been held, never approved.
   - Hence explicit timeouts, no hidden SDK retries, and a visible "primary → fallback → Hold" chain.
3. **The AI explanation said something false, and it taught me something.**
   - For a rejected duplicate file, the AI wrote that the vendor and total were "missing". They were only *skipped*.
   - My numeric guard (every number in the explanation must come from the facts) couldn't catch a *meaning* error.
   - Fix: control the inputs. Spell out "not checked", state that "only the listed rules are problems", and don't call the AI at all when nothing was read.
   - *"Guardrails on outputs aren't enough; you also constrain what the model is told."*
4. **The explanation guard rejected a *true* number, on principle.**
   - On the split-invoice overrun, the AI wrote "40 laptops remaining" (it computed 100 − 60).
   - The guard discarded the draft, because 40 wasn't in the facts it was given, and the template was used instead.
   - The fix wasn't to loosen the guard but to put "(40 still open)" in the rule's own message. *"The AI may restate facts; it may not do arithmetic we haven't verified."*
5. **Testing on real AI output found a flaw in *my* rule, not the AI's.**
   - On the bank-change invoice, the AI copied "CGST @ 9%" into the line's GST rate, and my rule held the invoice for "9% vs PO 18%".
   - But 9% CGST + 9% SGST *is* 18%: that's how same-state GST is printed in India. The rule was naive.
   - Fixed: half-rate on CGST/SGST invoices is accepted, while a genuinely wrong rate still holds.
   - *"Unit tests with perfect data passed; the live run with real AI output found the gap. That's why I test end to end."*
6. **The cheap model read a real scan perfectly.** I'd chosen the lite model on a clean PDF, with "re-test on scans" as an open caveat. On a tilted, noisy, image-only scan it got every field right. I closed the caveat with evidence instead of assuming.
7. **The race condition, proven on a real database.**
   - Two copies of the same invoice were processed at the same instant. Both passed the duplicate check, because neither was approved yet.
   - The database lock + balance re-check stopped the second (LEDGER-CHANGED → Hold). The ledger was posted exactly once.

---

## Phase 1: Process map

### Q1. "Why does your system ever auto-approve? Wouldn't an AP team feel safer if a human saw everything?"
**Model answer:**
> "A person still approves every invoice. They do it in advance, by writing the rules. The system auto-approves only when every check passes with evidence: known vendor, not a duplicate, a valid PO, and prices and quantities within tolerance. Anything uncertain goes to a person. Your team stops checking routine invoices and spends its time on the exceptions, which is where the money is lost. Every approval shows exactly which rules it passed, so it's fully auditable."

**Why it works:**
- It reframes "AI approving" as "your rules approving".
- Humans reviewing everything leads to fatigue and rubber-stamping, the brief's "tired person on a Friday afternoon".
- "Management by exception" is a phrase a CFO knows.
- The audit trail answers "can I trust it?"

**Trap to avoid:** saying only "it removes manual work". Always pair *efficiency* with *safety* (fail closed + audit trail).

### Q2. "You chose a 2-way match. What risk does that leave open, and how would you explain it to a CFO?"
**Model answer:**
> "Today the system checks that we're billed for what we ordered, at the agreed price, and never more than the PO allows. It doesn't yet check that the goods arrived. That needs the goods receipt from the warehouse, and the brief didn't include it. Exposure is capped, because the system never lets you pay beyond the PO's value. Goods-receipt matching is the first thing I'd add next: one more data source and one more check in the same pipeline."

**Why it works:** It names the gap honestly (paying for undelivered goods), shows the gap is bounded (the PO cap), and gives a concrete next step.

**Bonus point:** many companies use 2-way matching deliberately for **services** (consulting, SaaS, rent), because nothing physical is received.

**Trap to avoid:** confusing **GRN** (goods receipt) with GST (tax).

---

## Phase 2: Edge cases

### Q1. "Why these four edge cases and not, say, currency mismatch or tax errors?"
**Model answer:**
> "I picked four cases where money actually leaks: paying twice, overbilling spread across invoices, paying without a PO, and paying a fraudster. Each one is caught at a different layer: invoice history, the PO's running balance, the input itself, and the vendor master. Currency and tax mismatches are real, but they're simple deterministic checks that run on every invoice. I'd rather spend the demo on cases that need judgment."

**Why it works:** It shows a *framework* for choosing (money leak × layer), not a random list. It also shows currency and tax are handled, just not showcased.

**Traps to avoid:**
- Only **EC-D** (scan, no PO) is a messy-input case. A, C and E are controls after reading. Don't say "three of them are messy inputs."
- Keep rule names distinct. The 2% / ₹500 limit is the *price tolerance* rule. Tax is the GST arithmetic and rate check. Currency is the INR-only check.

### Q2. "Your system is 95% sure which PO a no-PO invoice belongs to. Why not just approve it?"
**Model answer:**
> "Because a PO is the company's authorisation to spend, and the vendor quoting it is the link between the invoice and that authorisation. If the system picks the PO, it's choosing which approval to charge, and that's a human judgment. 95% also means one in twenty is wrong. A wrong match uses up the wrong PO's balance, so the next genuine invoice on that PO gets wrongly held. And 'No PO, no pay' is a real AP policy that keeps vendors quoting PO numbers. The system still does the hard part: it finds the likely PO with evidence, and a reviewer confirms in one click."

**Why it works:** Three distinct reasons (authorisation, cascading errors, vendor discipline), plus it shows the human isn't doing busywork.

**Trap to avoid:** don't cite **GRN confirmation**. We're a 2-way match, so the system has no GRNs and you'd be asked where it checks them.

---

## Phase 3: Architecture & stack

### Q1. "What happens if Gemini misreads ₹1,18,000 as ₹1,81,000?"
**Model answer:**
> "Three independent checks would have to fail together. For text PDFs, code confirms every number appears in the document itself. For scans, the line items and GST have to add up to the total. And the total has to be within tolerance of the PO. A misread fails at least one of those, so the invoice is held, not paid. I deliberately don't give the PO to the model for a re-read, because that would teach it to agree with the PO and hide real overbilling."

**Why it works:** Layered defence; it shows you understand grounding vs arithmetic vs business checks, and it shows awareness of AI bias.

**Traps to avoid:**
- Text PDFs are **not** sent to Gemini as text. Gemini gets the PDF, and pdfplumber's text is used to **verify** Gemini's values (D-019).
- A second Gemini pass *with the PO as context* is dangerous: it biases the model toward the PO and can hide overbilling. A *blind* second read (without the PO) is the safe version, and it's parked as a next step.
- AP never edits the amount payable on a vendor invoice. A wrong invoice means a corrected invoice or credit note from the vendor. Correcting a *misread field* is different (parked idea).

### Q2. "You're on serverless with a 300-second limit and no background workers. What changes for a real company?"
**Model answer:**
> "At this volume, serverless isn't the bottleneck; a few hundred invoices a month is tiny. What changes is reliability and integration. I'd put a queue in front of an always-on worker so processing doesn't depend on anyone's browser, with retries when the AI service is slow. Invoices would come in by email, POs and vendors would sync live from the ERP, and approved invoices would post back automatically. Add user roles for who can resolve Holds, and monitoring."

**Why it works:** It corrects the false assumption (volume) and names the real concept (queue + worker = decoupling + retries) plus the business integrations a buyer cares about.

**Trap to avoid:** "put everything in Docker containers" isn't an answer by itself. Containers are packaging; the queue is the architecture.

---

## Phase 4: Data model
### Q1. "Why keep an append-only ledger instead of a 'billed amount' column on the PO? Isn't that over-engineering?"
**Model answer:**
> "It's how accounting already works: you never erase an entry, you post a correction. A single 'billed amount' number gets overwritten on every invoice, so if it's ever wrong, nobody can prove how it got there. With a ledger, every approved invoice adds a line: which invoice, which PO line, how much, who approved it, when. The open balance is just 'ordered minus the sum of the lines', and a correction is a new reversing line, so the history is never lost. And it isn't over-engineering: it's one table and one sum. For that small cost, an auditor can trace every rupee drawn against a PO."

**Why it works:** It answers *both* halves of the question. "Why" is auditability and the accounting principle. "Isn't it over-engineering" is that the cost is one table and one sum. Leading with "it's how accounting works" makes it instantly credible to a finance buyer.

**Trap to avoid:** reciting the implementation ("open amount = ordered − sum of rows") without the *so what*. Lead with the business reason, then the mechanism, then the cost.

### Q2. "Your code already checks for duplicates. Why also put a unique constraint in the database?"
**Model answer:**
> "Defence in depth. The code check is the smart layer: it catches disguised duplicates and explains why. But code has blind spots. If the same invoice is uploaded twice at the same moment, both runs check for duplicates before either is approved, both pass, and both get approved. Two reviewers could each approve a copy from the Hold queue, or a future bug could skip the check. The database constraint is the last line: it physically refuses a second approved invoice with the same vendor and invoice number, whatever path it came through. If it ever trips, the run fails closed to Hold. The code gives the explanation; the database gives the guarantee."

**Why it works:**
- It names a concrete failure (a race condition: two simultaneous runs that each check before the other commits) instead of a vague "bugs happen".
- It shows the two layers have different jobs: explanation vs guarantee.
- Paying twice is the most common AP loss, so it deserves two independent locks.

**Key concepts:**
- **Race condition:** two processes check the same thing at the same time, so both see "OK".
- **Defence in depth:** independent layers, so one failure isn't fatal.
- **The database as the last line of defence:** constraints hold whatever code path writes the data.

**Analogy for a non-technical buyer:** "The cashier checks every cheque, and the bank still won't clear the same cheque number twice."

---

## Phase 5: Happy path end to end
### Q1. "Your system uses AI to read invoices. How do you know it isn't making numbers up?"
**Model answer:**
> "Nothing the AI reads is trusted until code verifies it. For text PDFs, every key value has to appear in the document's own text layer, which I read separately with pdfplumber. The line items, GST and total have to add up. The GSTIN has to pass its check digit. And approval needs every check to pass with evidence. Anything off goes to Hold, never Approve. It works in practice: on the very first invoice, the AI calculated a GST total that wasn't printed, and the cross-check caught it."

**Why it works:** Three independent layers (grounding, arithmetic, format), plus the fail-closed rule and a true story as proof.

**Trap to avoid:** stopping at the mechanism. The story at the end is what makes it memorable.

### Q2. "What happens if Gemini goes down in the middle of your live demo?"
**One-liner:** "Each call has a timeout. If the main model fails, a fallback model from an older generation tries once. If both fail, the invoice is held, never approved. It's already happened for real: the main model returned 503s during testing and the fallback read the invoice."

**Practical facts:**
- Gemini limits are per Google *project*, not per key, so a backup key must come from a different project.
- A 503 means Google is overloaded, not that you're over your quota.

---

## Phase 6: Edge cases
### Q1. "Your bank-change check holds an invoice that is perfect in every other way. The vendor complains their payment is late. How do you defend that to the CFO?"
**Model answer:**
> "A day's delay costs the vendor a day. Paying a fraudster costs us the full amount, and it's usually gone for good: once money lands in a mule account, it's rarely recovered. Changed bank details are the most common sign of invoice fraud, and a fraudulent invoice is built to pass every other check. That's exactly why this one rule overrides a clean result. The fix is fast: one call to the number already on file, the vendor confirms, the vendor master is updated through its normal process, and the invoice is released the same day. It protects the vendor too, because otherwise their money gets stolen. And it only triggers when bank details change, not on every invoice."

**Why it works:** The cost comparison (delay vs a loss you can't recover), plus fast resolution, plus the fact that call-back verification is a standard control auditors expect.

**Trap to avoid:** mixing up the edge cases. "Perfect in every other way" = **EC-E (bank change)**. "No PO number" = EC-D. Rishi answered EC-D here the first time.

### Q2. "Your suspected-duplicate rule will sometimes hold a genuine invoice. How did you pick 30 days and ±₹1, and how would you tune it once this is live?"
**Model answer:**
> "Same vendor, same PO and the same total to the paisa within a few weeks is very unlikely to be a coincidence, so it's worth a person's two minutes. Duplicates rarely carry the same date: the usual pattern is that the vendor isn't paid, someone re-raises the invoice weeks later with a new date or number, and it looks brand new. So I use a window, not an exact date. Thirty days roughly matches a net-30 payment cycle, which is when vendors chase; ±₹1 only absorbs rounding. Those are sensible defaults, not data-derived. Once live, I'd tune them with evidence: the system's verdict is never overwritten and every reviewer decision is recorded, so I can see how often reviewers approve a DUP-SUSPECT hold. Mostly approved means it's too sensitive, so I shorten the window or require matching line items. A real duplicate found later means I widen it. The thresholds live in a policy file that finance can change without code, and recurring invoices like rent are already handled separately by service month."

**Why it works:**
- It explains *why a window and not the same date*.
- It's honest that the defaults are judgment, not data.
- It shows how to measure and tune, using an earlier design decision (D-023, the immutable system verdict next to the human outcome).

**Trap to avoid:** assuming a duplicate must have the same date. Disguised duplicates are re-dated or renumbered resends.

---

## Phase 7: UI
*(Questions asked. Model answers will be added after you answer.)*

### Q1. "Reviewers can't approve straight from the list; they have to open each invoice. Isn't that slower than it needs to be?"

### Q2. "The screen shows an AI-written explanation. What stops a reviewer from just trusting the AI's text instead of checking the evidence?"
