"""Offline verification: replay the HAR capture through every client method."""
import json, logging, sys, traceback
logging.basicConfig(level=logging.WARNING)
from whoscored import WhoScored, HarReplay

HAR = sys.argv[1] if len(sys.argv) > 1 else '/mnt/user-data/uploads/whoscored-web-filtered.har'
ws = WhoScored(transport=HarReplay(HAR), cache_dir=None)
fails = 0
def show(name, v, n=200):
    s = json.dumps(v, default=str, ensure_ascii=False)
    print(f'{name:30s} ok  {s[:n]}')
def sz(d):
    return {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in d.items()}
def run(name, fn):
    global fails
    try:
        show(name, fn())
    except Exception as ex:
        fails += 1; print(f'{name:30s} FAIL {type(ex).__name__}: {ex}'); traceback.print_exc(limit=2)

run('regions', lambda: (lambda r: {'n': len(r), 'tournaments': sum(len(x['tournaments']) for x in r)})(ws.regions()))
tp = ws.tournament_page('/regions/252/tournaments/2/england-premier-league')
run('tournament_page', lambda: sz(tp))
run('  seasons', lambda: tp['seasons'][:2]); run('  stages', lambda: tp['stages'][:2]); run('  calendar', lambda: {k: tp['calendar'][k] for k in ('min','max','fixtureDate')})
run('  standings', lambda: {k: v for k, v in ws.label_standings(tp['tables'][0]['standings'])[0].items() if k != 'matches'})
run('  standings match', lambda: ws.label_standings(tp['tables'][0]['standings'])[0]['matches'][0])
run('livescores', lambda: (lambda ls: {'tournaments': len(ls['tournaments']), 'matches': sum(len(t['matches']) for t in ls['tournaments'])})(ws.livescores('2026-09-19')))
run('stage_fixtures(25588)', lambda: (lambda fx: {'n': len(fx), 'first': {k: fx[0][k] for k in ('id','startTime','homeTeamName','awayTeamName','homeScore','awayScore','status')}})(ws.stage_fixtures(25588, '2026-08', '2027-05')))
run('team_fixtures(303)', lambda: (lambda tf: {'n': len(tf), 'first': {k: tf[0][k] for k in ('matchId','date','homeTeamName','awayTeamName','ftScore','htScore','teamResult','stageId')}})(ws.team_fixtures(303)))
run('incidents_summary', lambda: ws.incidents_summary(1982255))
run('match_centre(1983587)', lambda: (lambda mc: {'events': len(mc['events']), 'home': mc['home']['name'], 'players': len(mc['home']['players']), 'score': mc['score']})(ws.match_centre(1983587)))
run('match_page(live)', lambda: (lambda mp: {'events': len(mp['matchCentreData']['events']), 'ft': mp['matchCentreData']['ftScore'], 'eventTypes': len(mp['matchCentreEventTypeJson']), 'formations': len(mp['formationIdNameMappings'])})(ws.match_page(1983575, 'live')))
for kind, mid in (('show',1983575),('preview',1983575),('teamstatistics',1983587),('matchreport',1983575),('betting',1983575),('playerstatistics',1983587),('livestatistics',1983575)):
    run(f'match_page({kind})', lambda kind=kind, mid=mid: sz(ws.match_page(mid, kind)))
run('match_player_stats', lambda: (lambda ps: {'rows': len(ps['playerTableStats']), 'cols': len(ps['playerTableStats'][0]), 'statColumns': ps['statColumns'][:5]})(ws.match_player_stats(1983587, 174)))
run('opta_match_stat(t5)', lambda: ws.opta_match_stat(1983575, 25544, 211, 5)[:2])
run('opta_match_stat(t8)', lambda: ws.opta_match_stat(1983575, 25544, 211, 8))
run('opta_match_stat(t14)', lambda: ws.opta_match_stat(1983575, 25544, 211, 14))
run('predictions', lambda: ws.predictions(1983575))
run('team_statistics(stage)', lambda: (lambda ts: {'rows': len(ts['teamTableStats']), 'cols': ts['statColumns']})(ws.team_statistics('summaryteam', 'all', stage_id=25544)))
run('team_statistics(xg)', lambda: ws.team_statistics('xg-teamstats', 'summary', stage_id=25544, sort_by='xG')['teamTableStats'][0])
run('team_statistics(team shots)', lambda: ws.team_statistics('shots', 'zones', team_ids=303, field=None))
run('player_statistics(match)', lambda: (lambda pl: {'rows': len(pl['playerTableStats']), 'paging': pl['paging']})(ws.player_statistics('summary','all', stage_id=25544, team_ids='174,17', match_id=1983587)))
run('player_statistics(shots detailed)', lambda: ws.player_statistics('shots','zones', player_id=533923)['playerTableStats'][0])
run('player_statistics(top10)', lambda: (lambda pl: [p['name'] for p in pl['playerTableStats']][:5])(ws.player_statistics('summary','all', stage_id=25544, tournament_options='2', is_min_app=True, include_zero_values=False, number_of_players=10)))
run('player_statistics(xg)', lambda: ws.player_statistics('xg-stats','summary', player_id=533923)['playerTableStats'][0])
run('player_matches', lambda: (lambda pm: {'rows': len(pm['playerTableStats']), 'first': pm['playerTableStats'][0]})(ws.player_matches(533923, tournament_options='2')))
run('stage_stat(t6)', lambda: ws.stage_stat(25537, 303, 6)); run('stage_stat(t8 against)', lambda: ws.stage_stat(25537, 303, 8, against=True))
run('stage_stat(t16 formations)', lambda: ws.stage_stat(19802, 303, 16)[0][:5])
run('stage_teams_stat(t6)', lambda: ws.stage_teams_stat(25544, 6)[0][:2])
run('stage_player_stat', lambda: (lambda sq: {'rows': len(sq), 'first': {k: sq[0][k] for k in ('Name','Rating','Goals','Assists')}})(ws.stage_player_stat(25537, 287)))
run('betting_stat(t1)', lambda: ws.betting_stat(25537, 287, 1, 'home', period=1)); run('betting_stat(t21)', lambda: ws.betting_stat(25537, 303, 21))
run('form_tables', lambda: (lambda ft: {'rows': len(ft), 'first': ft[0][:8]})(ws.form_tables(1, 'Home', 1, 'six', 'desc')))
run('form_tables(streaks)', lambda: ws.form_tables(2, 'Home', 1, 'current', None, 'W')[0])
run('form_tables(perf)', lambda: ws.form_tables(3, 'Home', 1, None, 'desc')[0])
run('team_page(303)', lambda: sz(ws.team_page(303)))
run('team_fixtures_page(303)', lambda: len(ws.team_fixtures_page(303)))
run('team_archive', lambda: sz(ws.team_archive(303, 19802)))
run('team_statistics_page', lambda: sz(ws.team_statistics_page(303)))
run('team_referee_stats', lambda: ws.team_referee_stats(303, 13)['statisticsByReferee'][0])
run('player_page', lambda: (lambda pp: {'tournaments': len(pp['tournaments']), 'bio': pp['bio']})(ws.player_page(533923)))
run('player_history', lambda: [{k: r[k] for k in ('seasonName','tournamentName','teamName','apps','goal','rating')} for r in ws.player_history(533923)][:3])
run('referee_page', lambda: sz(ws.referee_page(89)))
run('referee_stats_by_team', lambda: ws.referee_stats_by_team(89)['statisticsByTeam'][0])
run('referee_stats_by_tournament', lambda: ws.referee_stats_by_tournament(89)['statisticsByTournamentTemplate'][0])
run('stage_referee_stats', lambda: ws.stage_referee_stats(25544)['statisticsByReferee'][0])
run('stage_team_statistics_page', lambda: sz(ws.stage_team_statistics_page(252, 2, 11141, 25544)))
run('stage_player_statistics_page', lambda: (lambda sp: {'assists': len(sp['playerAssistData']), 'first': sp['playerAssistData'][0]})(ws.stage_player_statistics_page(252, 2, 11141, 25544)))
print('\nFAILURES:', fails)
sys.exit(1 if fails else 0)
