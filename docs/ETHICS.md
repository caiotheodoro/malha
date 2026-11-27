# ETHICS

## Data provenance

- **All inputs are public or synthetic.** Government spec documents (leiautes,
  INs, laws), public open-data (SICONFI MSC, CGU NF-e, CVM DFP, CNPJ registry
  for *distributions* only), and generator-produced artifacts.
- **No private tax data.** Real company ECDs/EFDs are sigilo fiscal — never
  solicited, never used. Synthetic companies carry verifiably unassigned
  CNPJs (check-digit valid, reserved range).
- **No person data.** e-Social/payroll expansion deferred partly on this;
  when it comes, persons are synthetic too (CPF from reserved range).

## Intended use

Research environment: train and measure agents that review fiscal filings.
Dual-use consideration, stated plainly: a tool that finds what the fisco's
malha would find helps compliance *and* helps a bad actor pre-check a
fraudulent filing. Mitigation is the same as the domain's: the env rewards
*correct substance*, and the defect classes model negligence and error, not
fraud tradecraft. We do not publish a "how to evade malha" guide; the
taxonomy models what auditors already look for. If a result ever reads as an
evasion manual, it does not ship.

## Automation honesty

Findings assist; they never file, never sign, never accuse a real entity.
The environment's own framing (an auditor reviews before submission) keeps a
human accountable in the loop by design.
