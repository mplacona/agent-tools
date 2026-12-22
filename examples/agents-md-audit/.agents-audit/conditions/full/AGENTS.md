# Orders API: guide for AI agents

## Overview

This is the Orders API. It is a Python project that handles orders. The `orders/` folder contains the source code, the `tests/` folder contains the tests and the `tools/` folder contains tools. The data model is in `orders/models.py` and the request handling is in `orders/api.py`.

## Data model

An `Order` has an `id`, a `customer_email`, a `total_cents` and a `currency`. The currency defaults to GBP. The total can't be negative.

## Coding standards

- Always write clean, readable and maintainable code.
- Always follow Python best practices.
- Use descriptive variable names.
- Never write overly complex functions.
- Make sure all code is well tested.

## Money

- Money is always an integer number of minor units, in a field ending `_cents`. Never use floats for money.

## Schema

- Never edit `schema.json` by hand. It is generated. Run `make schema` after changing the model.
- The generator is `scripts/generate_schema.py`.

## Changelog

- Always add a line to `CHANGELOG.md` for every new public field, with the field name in backticks. Partners read it.

## Testing

- Run `make test` before you finish.
- Run `make lint` before you finish.
- Tests use the standard library's `unittest`.

## Current status (as of March)

- Migration to the new schema generator is in progress. Ask Sam before touching it.
- TODO: add refunds.
