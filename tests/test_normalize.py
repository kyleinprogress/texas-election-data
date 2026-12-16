from txelections.cli import normalize, read_rows

def test_senate(tmp_path):
    p=tmp_path/'sample.csv'
    p.write_text('CNTYVTD,VTDKEY,AllredD_24G_U.S. Sen,CruzR_24G_U.S. Sen,AndrusW_24G_U.S. Sen\n0010001,1,330,742,0\n')
    t,v=normalize(read_rows(p),'2024_general',{'id':'x','name':'U.S. Senator'},'2024-general')
    assert not t and len(v)==3
    assert v[0][2]=='0010001' and v[0][-1]==330
    assert v[2][-2:] == ('W',0)

def test_turnout(tmp_path):
    p=tmp_path/'sample.json'
    p.write_text('[{"CNTYVTD":"0010001","VTDKEY":1,"Voter_Registration":1870,"Turnout":1118,"Spanish_Surname_Voter_Registration":208,"Spanish_Surname_Turnout":0.071936057}]')
    t,v=normalize(read_rows(p),'2024_general',{'id':'y','name':'Voter Data'},'2024-general')
    assert not v and t[0][-4:]==(1870,1118,208,0.071936057)


def test_suffixed_vtd_fixture():
    from pathlib import Path
    rows = read_rows(Path(__file__).parent / 'fixtures' / 'suffixed_vtds.csv')
    t, votes = normalize(rows, '2024_general', {'id': 'judge', 'name': 'Judge'}, '2024-general')
    assert not t
    assert [v[2] for v in votes] == [r['CNTYVTD'] for r in rows]
    assert sum(v[-1] for v in votes) == 780
    assert votes[0][2] != votes[1][2]


def test_suffixed_turnout():
    rows = [{'CNTYVTD': '0050010A', 'VTDKEY': 1, 'Voter_Registration': 100, 'Turnout': 60}]
    turnout, votes = normalize(rows, '2024_general', {'id': 'turnout', 'name': 'Turnout'}, '2024-general')
    assert not votes
    assert turnout[0][2] == '0050010A'
    assert turnout[0][-4:-2] == (100, 60)


def test_invalid_vtds_rejected():
    import pytest
    for code in ('', '4392827AA', '4392827!', 'ABCDEFG', '４３９２８２７', '123456789'):
        with pytest.raises(ValueError, match='Invalid CNTYVTD'):
            normalize([{'CNTYVTD': code, 'VTDKEY': 1}], '2024_general', {'id': 'x', 'name': 'x'}, '2024-general')
