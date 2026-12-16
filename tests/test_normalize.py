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
