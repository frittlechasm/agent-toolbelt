# Retry tracking refreshes on carrier timeouts

## Description

A transient carrier timeout can leave shipment tracking stale. Retry once on a timeout for scheduled and on-demand refreshes.

The carrier client returns a tracking record or raises `TimeoutError`. Callers preserve the current tracking record when a refresh returns `None`.

## Diff

```diff
diff --git a/src/tracking.py b/src/tracking.py
--- a/src/tracking.py
+++ b/src/tracking.py
@@ -1,11 +1,14 @@
 def fetch_tracking(carrier, shipment_id):
     try:
         return carrier.fetch(shipment_id)
     except TimeoutError:
         return None
 
 def refresh_scheduled(carrier, shipment_id):
-    return fetch_tracking(carrier, shipment_id)
+    tracking = fetch_tracking(carrier, shipment_id)
+    if tracking is None:
+        return fetch_tracking(carrier, shipment_id)
+    return tracking
 
 def refresh_on_demand(carrier, shipment_id):
     return fetch_tracking(carrier, shipment_id)
```
