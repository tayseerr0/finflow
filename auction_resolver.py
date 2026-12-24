def resolver(offer, merchants, decisions, rng):
    """Return the winning merchant ID or None, using rng only to break ties."""
    eligible_ids = set()
    for decision in decisions:
        if decision["action"] != "BUY" or decision["offer"] != offer:
            continue

        merchant_id = decision["merchant_id"]
        if merchant_id not in merchants:
            continue

        merchant = merchants[merchant_id]
        if merchant["budget"] >= offer["price"]:
            eligible_ids.add(merchant_id)

    candidates = sorted(eligible_ids)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return rng.choice(candidates)
