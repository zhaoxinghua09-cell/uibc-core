# When each receipt landed

The slot can check a receipt's shape, its challenge and its own run time. It cannot know when the file arrived unless somebody writes that down at the merge. This is that list, and the slot refuses a receipt whose declared run is later than its arrival.

**No receipt has landed yet, so this is empty.** An empty log is the honest state; it is not `verified`, and it is not a placeholder to be filled later.

## The rule

a receipt's declared run time may not be later than the arrival recorded here; the arrival is written by whoever lands the file, not by the runner
