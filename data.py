"""Sample data: a fictional US consumer-goods company (one product, annual figures)."""
import pandas as pd

# name, lat, lon, capacity (units/yr), production cost ($/unit)
PLANTS = pd.DataFrame(
    [
        ("Allentown, PA", 40.61, -75.49, 450_000, 11.40),
        ("Greenville, SC", 34.85, -82.40, 400_000, 10.60),
        ("Waco, TX", 31.55, -97.15, 450_000, 10.20),
        ("Stockton, CA", 37.96, -121.29, 350_000, 12.10),
    ],
    columns=["plant", "lat", "lon", "capacity", "unit_cost"],
)

# name, lat, lon, capacity (units/yr), fixed cost ($/yr), handling cost ($/unit)
DCS = pd.DataFrame(
    [
        ("Harrisburg, PA", 40.27, -76.88, 320_000, 620_000, 0.85),
        ("Atlanta, GA", 33.75, -84.39, 300_000, 540_000, 0.75),
        ("Columbus, OH", 39.96, -83.00, 300_000, 500_000, 0.70),
        ("Chicago, IL", 41.88, -87.63, 320_000, 650_000, 0.90),
        ("Memphis, TN", 35.15, -90.05, 280_000, 430_000, 0.65),
        ("Dallas, TX", 32.78, -96.80, 320_000, 520_000, 0.70),
        ("Kansas City, MO", 39.10, -94.58, 250_000, 420_000, 0.65),
        ("Denver, CO", 39.74, -104.99, 200_000, 480_000, 0.80),
        ("Reno, NV", 39.53, -119.81, 280_000, 460_000, 0.75),
        ("Ontario, CA", 34.06, -117.65, 320_000, 700_000, 0.95),
    ],
    columns=["dc", "lat", "lon", "capacity", "fixed_cost", "handling_cost"],
)

# name, lat, lon, demand (units/yr)
CUSTOMERS = pd.DataFrame(
    [
        ("New York", 40.71, -74.01, 78_000), ("Los Angeles", 34.05, -118.24, 66_000),
        ("Chicago Metro", 41.85, -87.75, 45_000), ("Dallas-Fort Worth", 32.75, -97.10, 40_000),
        ("Houston", 29.76, -95.37, 37_000), ("Washington DC", 38.91, -77.04, 33_000),
        ("Miami", 25.76, -80.19, 32_000), ("Philadelphia", 39.95, -75.17, 31_000),
        ("Atlanta Metro", 33.80, -84.30, 31_000), ("Phoenix", 33.45, -112.07, 26_000),
        ("Boston", 42.36, -71.06, 26_000), ("San Francisco", 37.77, -122.42, 24_000),
        ("Riverside", 33.98, -117.37, 23_000), ("Detroit", 42.33, -83.05, 22_000),
        ("Seattle", 47.61, -122.33, 21_000), ("Minneapolis", 44.98, -93.27, 19_000),
        ("San Diego", 32.72, -117.16, 17_000), ("Tampa", 27.95, -82.46, 17_000),
        ("Denver Metro", 39.70, -104.90, 16_000), ("St. Louis", 38.63, -90.20, 14_000),
        ("Baltimore", 39.29, -76.61, 14_000), ("Charlotte", 35.23, -80.84, 14_000),
        ("Orlando", 28.54, -81.38, 14_000), ("San Antonio", 29.42, -98.49, 13_000),
        ("Portland", 45.52, -122.68, 13_000), ("Sacramento", 38.58, -121.49, 12_000),
        ("Pittsburgh", 40.44, -80.00, 12_000), ("Austin", 30.27, -97.74, 12_000),
        ("Las Vegas", 36.17, -115.14, 12_000), ("Cincinnati", 39.10, -84.51, 11_000),
        ("Kansas City Metro", 39.05, -94.55, 11_000), ("Columbus Metro", 40.00, -82.95, 11_000),
        ("Indianapolis", 39.77, -86.16, 11_000), ("Cleveland", 41.50, -81.69, 10_000),
        ("Nashville", 36.16, -86.78, 10_000), ("Salt Lake City", 40.76, -111.89, 6_500),
        ("Oklahoma City", 35.47, -97.52, 7_000), ("New Orleans", 29.95, -90.07, 6_500),
        ("Albuquerque", 35.08, -106.65, 4_500), ("Boise", 43.62, -116.20, 4_000),
    ],
    columns=["customer", "lat", "lon", "demand"],
)
