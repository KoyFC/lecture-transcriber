"""Audio capture and storage. All audio in the application is 16 kHz mono signed 16-bit."""

SAMPLE_RATE = 16_000
BLOCK_SAMPLES = SAMPLE_RATE // 10  # sources deliver 100 ms at a time
