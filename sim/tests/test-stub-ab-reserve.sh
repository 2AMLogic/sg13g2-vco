#!/usr/bin/env bash
exec bash "$(dirname "$0")/_ab-reserve-fixture.sh" \
  tank-stub-load run_stub_ab.sh STUB_AB
