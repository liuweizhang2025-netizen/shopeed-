"""Offline checks for one aligned campaign. Rates are percentage points."""
from math import isfinite


def classify(spend, orders, prior_spend, prior_orders, ctr, cvr,
             units=None, prior_units=None, *, click_limit=2, sale_limit=3):
    for n in (orders, prior_orders, units, prior_units):
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("需要非负整数")
    for x in (spend, prior_spend, ctr, cvr, click_limit, sale_limit):
        if x is not None and (not isfinite(x) or x < 0):
            raise ValueError("数值无效")

    def cost(s, n):
        return s / n if n and s is not None else None

    current, prior = cost(spend, orders), cost(prior_spend, prior_orders)
    return dict(cost=current, prior=prior,
                change=current / prior - 1 if prior and current is not None else None,
                units_change=units - prior_units if None not in (units, prior_units) else None,
                low_click=None if ctr is None else ctr < click_limit,
                low_sale=None if cvr is None else cvr < sale_limit)
