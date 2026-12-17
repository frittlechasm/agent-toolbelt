# Archived members appear in the active members CSV

## Support report

An admin filters the members list to Active and clicks Export on page 1.
Page 1 shows Mina, page 2 shows Luis. Both are active. The downloaded CSV includes Mina, Luis and Jo. Jo is archived.
The admin uses this list to send renewal reminders.

## Discussion

- Support wonders whether the export is cached.
- Engineering hasn't reproduced the bug yet. There is no patch.

## Acceptance criteria

Export every member matching the filter, across all pages. Exclude archived members when Active is selected.
