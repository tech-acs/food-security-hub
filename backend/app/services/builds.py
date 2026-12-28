"""One large shared build at a time.

Results for every country at once are kept per process and rebuilt after a restart or a data load. Such a build holds
50 to 120 MB while it runs. Without the lock, eight visitors arriving together each ran their own, and the API reached
about 950 MB on a host with 512. The first request builds; the others wait for it, then find the result kept.
Reentrant, because one build may ask for another."""
import threading

BUILD_LOCK = threading.RLock()
