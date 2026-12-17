"""Published analytical metric definitions."""

VERSION = 1


def metric(identifier, category, numerator, denominator=None, expression=None, *,
           unit='count', limitation=None):
    demographic = category == 'demographic'
    contest = category in {'contest', 'contest_comparison'}
    comparison = category.endswith('comparison')
    return dict(
        metric_id=identifier, display_name=identifier.replace('_', ' ').capitalize(),
        description=expression or numerator, category=category, numerator=numerator,
        denominator=denominator, expression=expression or numerator, unit=unit,
        levels=['vtd', 'county', 'state'], election_types=['general'],
        contest_types=['reviewed single-selection'] if contest and identifier in {
            'contest_participation_rate', 'contest_ballot_gap'} else ['reported contest'] if contest else [],
        aggregation='Aggregate underlying counts before calculating; never average ratios',
        missing='NULL when any required observation is missing', zero_denominator='NULL',
        sources=['TLC election figures', 'verified TLC geography'] + (['TLC 2020 Census counts'] if demographic else []),
        quality_dependencies=['contest coverage and scoped flags'] if contest else ['participation coverage and scoped flags'],
        demographic_observed_on='2020-04-01' if demographic else None,
        compatibility='Same geography vintage and eligible reviewed pair' if comparison else 'Same geography vintage',
        limitations=limitation, display_precision=0 if unit=='count' else 2, version=VERSION,
    )


def registry():
    metrics = [
        metric('registered_voters','participation','reported registration'),
        metric('ballots_cast','participation','reported TLC turnout'),
        metric('turnout_rate','participation','ballots_cast','registered_voters','ballots_cast / registered_voters',unit='fraction'),
        metric('nonvoter_count','participation','registered_voters − ballots_cast'),
        metric('candidate_votes','contest','reported source candidate votes'),
        metric('contest_votes','contest','sum of candidate votes; all reported options required'),
        metric('candidate_vote_share','contest','candidate_votes','contest_votes','candidate_votes / contest_votes',unit='fraction'),
        metric('party_votes','contest','votes of reviewed party candidates',limitation='Only reviewed candidate mappings contribute'),
        metric('party_vote_share','contest','party_votes','contest_votes','party_votes / contest_votes',unit='fraction'),
        metric('two_party_vote_share','contest','party_votes','Democratic + Republican votes',
               'party_votes / (democratic_votes + republican_votes)',unit='fraction'),
        metric('two_party_margin_pp','contest','Republican share − Democratic share','Democratic + Republican votes',
               '100 × (republican_votes − democratic_votes) / (democratic_votes + republican_votes)',unit='percentage points'),
        metric('contest_participation_rate','contest','contest_votes','reported ballots in the same reporting VTDs',
               'contest_votes / reporting_ballots',unit='fraction'),
        metric('contest_ballot_gap','contest','reporting_ballots − contest_votes',
               limitation='Negative values are observed source differences'),
        metric('population_2020','demographic','published population'),
        metric('voting_age_population_2020','demographic','published population age 18 and older'),
        metric('under_18_population_2020','demographic','population − voting-age population'),
        metric('voting_age_population_share','demographic','voting_age_population_2020','population_2020',
               'voting_age_population_2020 / population_2020',unit='fraction'),
        metric('registered_per_2020_vap','demographic','registered_voters','voting_age_population_2020',
               'registered_voters / voting_age_population_2020',unit='fraction',limitation='Fixed 2020 resident baseline; no eligibility inference'),
        metric('ballots_per_2020_vap','demographic','ballots_cast','voting_age_population_2020',
               'ballots_cast / voting_age_population_2020',unit='fraction',limitation='Fixed 2020 resident baseline; no eligibility inference'),
        metric('demographic_category_share','demographic','published category count','documented population or VAP universe',
               'category count / corresponding population universe',unit='fraction',limitation='Categories can overlap'),
        metric('turnout_change_pp','participation_comparison','comparison turnout rate − baseline turnout rate',
               expression='100 × (T1 − T0)',unit='percentage points'),
        metric('registration_component','participation_comparison','(R1 − R0) × (T0 + T1) / 2',
               unit='ballots',limitation='Symmetric mathematical decomposition at selected level; noncausal'),
        metric('turnout_component','participation_comparison','(T1 − T0) × (R0 + R1) / 2',
               unit='ballots',limitation='Symmetric mathematical decomposition at selected level; noncausal'),
        metric('vote_share_change_pp','contest_comparison','100 × (comparison party vote share − baseline party vote share)',
               unit='percentage points'),
        metric('vote_margin_change_pp','contest_comparison','comparison two-party margin − baseline two-party margin',
               unit='percentage points'),
    ]
    for kind in ('registration','ballot'):
        metrics += [
            metric(kind+'_change_count','participation_comparison',f'comparison {kind} − baseline {kind}'),
            metric(kind+'_change_pct','participation_comparison',f'{kind}_change_count',f'baseline {kind}',
                   f'100 × {kind}_change_count / baseline {kind}',unit='percent'),
        ]
    return metrics
