# Tools image + strace, for classify_stored.sh only. Never used for grading.
FROM kolmo-tools:dev
RUN apt-get update && apt-get install -y --no-install-recommends strace && rm -rf /var/lib/apt/lists/*
