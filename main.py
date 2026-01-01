import argparse
import time

from homeharvest import scrape_property
import pandas as pd
from geopy.geocoders import Nominatim
import folium
from folium.plugins import MarkerCluster

def get_for_sale_under_avg(zipcodes, num_days):
    results = []

    for zipc in zipcodes:
        sold = scrape_property(
            location=zipc,
            listing_type="sold",
            past_days=num_days
        )

        if sold.empty:
            continue

        avg_ppsf = float(sold["price_per_sqft"].mean().round(2))

        for_sale = scrape_property(
            location=zipc,
            listing_type="for_sale"
        )

        if for_sale.empty:
            continue

        filtered = for_sale[for_sale["price_per_sqft"] <= avg_ppsf].copy()
        filtered["zip"] = zipc
        filtered["avg_price_per_sqft"] = avg_ppsf

        results.append(filtered)

    return pd.concat(results, ignore_index=True) if results else pd.DataFrame()

def geocode_addresses(df, address_col="address", user_agent="my_map_app", sleep=1.0):
    """
    Adds 'lat' and 'lon' columns to df by geocoding address_col.
    NOTE: Nominatim (OpenStreetMap) is rate-limited; sleep=1.0 is polite.
    """
    geolocator = Nominatim(user_agent=user_agent, timeout=10)

    lats, lons = [], []
    for addr in df[address_col].fillna("").astype(str):
        if not addr.strip():
            lats.append(None); lons.append(None); continue

        try:
            loc = geolocator.geocode(addr)
            if loc:
                lats.append(loc.latitude)
                lons.append(loc.longitude)
            else:
                lats.append(None); lons.append(None)
        except Exception:
            lats.append(None); lons.append(None)

        time.sleep(sleep)

    out = df.copy()
    out["lat"] = lats
    out["lon"] = lons
    return out


def make_hover_map(df, lat_col="lat", lon_col="lon",
                   hover_cols=("address",),
                   popup_cols=(),
                   start_zoom=11):
    """
    Returns a folium.Map with clustered markers and hover tooltips.
    """
    d = df.dropna(subset=[lat_col, lon_col]).copy()
    if d.empty:
        raise ValueError("No rows with lat/lon. Geocode first (or check your data).")

    center = [d[lat_col].mean(), d[lon_col].mean()]
    m = folium.Map(location=center, zoom_start=start_zoom)

    cluster = MarkerCluster().add_to(m)

    for _, row in d.iterrows():
        # Hover text (shows on hover)
        hover_text = "<br>".join([f"{c}: {row.get(c, '')}" for c in hover_cols])

        # Popup (optional; shows on click)
        popup_text = None
        if popup_cols:
            popup_text = folium.Popup(
                "<br>".join([f"{c}: {row.get(c, '')}" for c in popup_cols]),
                max_width=350
            )

        folium.CircleMarker(
            location=[row[lat_col], row[lon_col]],
            radius=6,
            tooltip=folium.Tooltip(hover_text, sticky=True),
            popup=popup_text,
            fill=True
        ).add_to(cluster)

    return m


def main():
    parser = argparse.ArgumentParser(
        description="Find undervalued homes by comparing for-sale listings to recent sold prices."
    )
    parser.add_argument(
        "zipcodes",
        nargs="+",
        help="One or more zip codes to search"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=90,
        help="Number of days to look back for sold properties (default: 90)"
    )
    parser.add_argument(
        "--map",
        action="store_true",
        help="Output an interactive HTML map instead of CSV"
    )
    parser.add_argument(
        "--output",
        default="undervalued_homes",
        help="Output filename without extension (default: undervalued_homes)"
    )

    args = parser.parse_args()

    print(f"Searching {len(args.zipcodes)} zip code(s) for undervalued homes...")
    df = get_for_sale_under_avg(args.zipcodes, args.days)

    if df.empty:
        print("No undervalued properties found.")
        return

    print(f"Found {len(df)} undervalued properties.")

    if args.map:
        print("Geocoding addresses (this may take a while)...")
        df = geocode_addresses(df, address_col="full_street_line")
        m = make_hover_map(
            df,
            hover_cols=("full_street_line", "price", "price_per_sqft", "avg_price_per_sqft")
        )
        output_file = f"{args.output}.html"
        m.save(output_file)
        print(f"Map saved to {output_file}")
    else:
        output_file = f"{args.output}.csv"
        df.to_csv(output_file, index=False)
        print(f"Data saved to {output_file}")


if __name__ == "__main__":
    main()