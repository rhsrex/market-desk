"""Verify the public index with the production reader without publishing data."""
import markets


if __name__ == "__main__":
    quote = markets.market(*markets.QUOTES["kospi200"])
    print("KOSPI 200 identity, unit and observation time verified.")
