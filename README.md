# open-mcp-tools

Small MCP servers over open government data. Use them from any MCP client, or call them from [hedwigai](https://www.hedwigai.com), which runs them on demand from the registry in this repository.

| Tool | Answers | Data | On the web |
|---|---|---|---|
| `uk-sold-prices` | What homes at a postcode sold for since 1995 | HM Land Registry | [Sold house prices](https://www.hedwigai.com/lookup/uk-sold-prices) |
| `uk-flood-zone` | Which flood zone a postcode in England is in | Environment Agency | [Flood zone by postcode](https://www.hedwigai.com/lookup/uk-flood-zone) |
| `uk-planning-check` | Conservation areas, Article 4 directions and listed buildings at a postcode in England | planning.data.gov.uk | [Conservation area check](https://www.hedwigai.com/lookup/uk-planning-check) |
| `uk-crime` | Recorded crime within a mile of a postcode in England or Wales | data.police.uk | [Crime by postcode](https://www.hedwigai.com/lookup/uk-crime) |
| `uk-house-price-index` | The average house price in a UK area, month by month | UK House Price Index | [Average house price](https://www.hedwigai.com/lookup/uk-house-price-index) |
| `npi-lookup` | US healthcare providers by number, name, or specialty and city | NPI registry | [NPI lookup](https://www.hedwigai.com/lookup/npi) |
| `federal-contracts` | Who won which US federal contracts | USAspending.gov | [Federal contract search](https://www.hedwigai.com/lookup/federal-contracts) |
| `exclusion-check` | Who is excluded from US federal healthcare programs, by name or NPI | OIG exclusion list (LEIE) | [OIG exclusion check](https://www.hedwigai.com/lookup/oig-exclusions) |
| `doctor-payments` | What drug and device companies paid a US doctor, or paid each year | CMS Open Payments | [Doctor payments](https://www.hedwigai.com/lookup/doctor-payments) |
| `nursing-homes` | US nursing homes with ratings, staffing, owner and fines | CMS Care Compare | [Nursing home lookup](https://www.hedwigai.com/lookup/nursing-homes) |
| `hospital-lookup` | Hospitals in a US state or city, most beds first | CMS Provider of Services | [Hospitals by beds](https://www.hedwigai.com/lookup/hospitals) |
| `nonprofit-lookup` | US nonprofits by name, EIN or place, with 501(c) status, revenue and assets | IRS Business Master File | [501(c)(3) lookup](https://www.hedwigai.com/lookup/nonprofits) |
| `vin-decoder` | Up to 20 VINs at once, with the recalls for each model | NHTSA | [VIN decoder](https://www.hedwigai.com/lookup/vin) |

None of them needs an API key.

## Run one yourself

```bash
uvx --from git+https://github.com/un-seen/open-mcp-tools uk-sold-prices
```

In Claude Code:

```bash
claude mcp add uk-sold-prices -- uvx --from git+https://github.com/un-seen/open-mcp-tools uk-sold-prices
```

In Codex:

```bash
codex mcp add uk-sold-prices -- uvx --from git+https://github.com/un-seen/open-mcp-tools uk-sold-prices
```

## Run them from hedwigai

Connect `https://mcp.hedwigai.com` to your assistant and ask for the data. Its shell has the same tools:

```bash
open-tools list
open-tools run uk-sold-prices postcode="M20 2WS" type=flat
```

The answer can go straight into a versioned workbook that every assistant you use can open.

## Add a tool

Each tool is one file in `tools/`, checked against `registry.schema.json`. The server can live here or in another repository, in Python or Node.

1. Pin the code to an exact version or a full commit. A branch name is refused.
2. List every site the tool must reach in `hosts`. It runs in its own container and can reach nothing else.
3. Say what the data's owner allows, in `data.rights`. Tools that scrape a site against its terms are not accepted.
4. Give a test question whose answer you know. It is asked again every few hours, and a tool that gets it wrong is taken offline until it is right.
5. Tools must work without a secret. The container has none to give.

`page` is the tool's page on hedwigai.com, which shows the answer to its first example from `examples.json`. Then build and check:

```bash
pip install -e '.[dev]'
python scripts/build.py
python scripts/ask.py --test
python scripts/ask.py --examples
```

## Credits

`uk-sold-prices` and `uk-house-price-index` read a copy of the two files HM Land Registry publishes each month. hedwigai keeps the copy and answers one postcode or one area at a time.

Contains HM Land Registry data © Crown copyright and database right 2021. This data is licensed under the Open Government Licence v3.0. If you show the addresses, read [Land Registry's terms for address data](https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads) first.

The code is MIT licensed.
