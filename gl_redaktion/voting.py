"""Pure helpers shared by the portal and model tests."""
def tally(eligible, votes):
    eligible = set(eligible)
    yes = sum(votes.get(key) == 'yes' for key in eligible)
    no = sum(votes.get(key) == 'no' for key in eligible)
    pending = len(eligible) - yes - no
    return {'yes': yes, 'no': no, 'pending': pending, 'total': len(eligible),
            'state': 'red' if no else 'green' if eligible and not pending else 'orange'}
