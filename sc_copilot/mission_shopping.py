"""Indicative purchase costs from local item snapshots only."""
from dataclasses import dataclass
from decimal import Decimal

from .location_intelligence import name
from .signature_advisor import quote_rows

QUOTE_DAYS = 30


@dataclass(frozen=True)
class Candidate:
    description: str
    price: Decimal | None
    source: str
    quotes: tuple = ()

    def order(self):
        return self.price is None, self.price, self.description.casefold()

    def display(self):
        return f'{self.description} · {self.source}'


def candidate(item, port):
    description = f"{item['name']} on {port['name']} ({item['version']})"
    try:
        quotes = quote_rows(item, QUOTE_DAYS)
    except (ValueError, OverflowError):
        quotes = []
    if quotes:
        ident, terminal, price, stamp = quotes[0]
        source = f'{price:,.2f} aUEC at {terminal} (terminal {ident}, {stamp.date()})'
        return Candidate(description, price, source, tuple(quotes))
    shops = item.get('shops')
    if isinstance(shops, list):
        for shop in shops[:500]:
            if not isinstance(shop, dict):
                continue
            title = name(shop.get('shop')) or name(shop.get('name'))
            location = name(shop.get('location'))
            if title:
                place = f'{title} at {location}' if location else title
                return Candidate(description, None, f'Price unknown. Check {place} (sale unconfirmed)')
    return Candidate(description, None, 'No recent purchase quote or named shop')


def budget(options, reported):
    """Count one cheapest quoted alternative per distinct part, even across roles."""
    lines = []
    for group, title in ((reported, 'Reported gaps'), (options.keys() - reported, 'Possible gaps')):
        if not group:
            continue
        prices = [options[key][0].price for key in group
                  if options[key] and options[key][0].price is not None]
        if not prices:
            detail = 'Cost unknown'
        elif len(prices) == len(group):
            detail = f'Estimated total {sum(prices):,.2f} aUEC'
        else:
            detail = f'Known subtotal {sum(prices):,.2f} aUEC'
        lines.append(f'{title} · {detail} ({len(prices)} of {len(group)} part types priced).')
    if lines:
        lines.append(f'One unit per part type at the lowest matching local quote within {QUOTE_DAYS} days. '
                     'Travel costs extra. Verify fit, stock and prices in game.')
    return lines
