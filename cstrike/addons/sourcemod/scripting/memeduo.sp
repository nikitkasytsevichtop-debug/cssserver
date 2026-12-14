#pragma semicolon 1
#pragma newdecls required
#include <sourcemod>
#include <sdktools>
#include <cstrike>
#undef REQUIRE_PLUGIN
#include <adminmenu>

public Plugin myinfo = { name = "Meme Duo", author = "Duo", description = "Team skins for CS:S", version = "1.0.0" };
#define CT "models/player/memeduo/ct_focus.mdl"
#define TT "models/player/memeduo/t_chill.mdl"
static const char resources[][] = {
    CT, TT,
    "models/player/memeduo/ct_focus.vvd", "models/player/memeduo/t_chill.vvd",
    "models/player/memeduo/ct_focus.dx90.vtx", "models/player/memeduo/t_chill.dx90.vtx",
    "materials/models/player/memeduo/portraits.vmt", "materials/models/player/memeduo/portraits.vtf",
    "materials/models/player/memeduo/gear.vmt", "materials/models/player/memeduo/gear.vtf"
};
bool enabled=true, ready, owned;
char saved[MAXPLAYERS+1][PLATFORM_MAX_PATH], state[PLATFORM_MAX_PATH];
int team[MAXPLAYERS+1], oldMode;
TopMenu admin;
ConVar duel;
public void OnPluginStart() {
    if (GetEngineVersion()!=Engine_CSS) SetFailState("Requires Counter-Strike: Source");
    BuildPath(Path_SM,state,sizeof(state),"data/memeduo.disabled");
    enabled=!FileExists(state);
    RegAdminCmd("sm_duo",Toggle,ADMFLAG_GENERIC,"sm_duo [0|1|status]");
    HookEvent("player_spawn",Spawn,EventHookMode_Post);
    HookEvent("player_team",Team,EventHookMode_Post);
    CreateTimer(1.0,Maintain,_,TIMER_REPEAT);
    if(LibraryExists("adminmenu")){
        TopMenu m=GetAdminTopMenu();
        if(m!=null) OnAdminMenuReady(m);
    }
}
public void OnMapStart(){
    ready=false;
    for(int i=1;i<=MaxClients;i++) team[i]=0;
    for(int i=0;i<sizeof(resources);i++) if(!FileExists(resources[i],true)){
        LogError("Missing file %s. Keeping standard models.",resources[i]); return;
    }
    for(int i=0;i<sizeof(resources);i++) AddFileToDownloadsTable(resources[i]);
    if(PrecacheModel(CT,true)<=0 || PrecacheModel(TT,true)<=0) {LogError("Cannot precache Duo");return;}
    ready=true;
}
public void OnConfigsExecuted(){
    SyncDuel();
    LogToFileEx("addons/sourcemod/logs/memeduo.log","DUO_READY models=%d enabled=%d",ready,enabled);
}
public void OnMapEnd(){ ready=false; ReleaseDuel(); }
public void OnClientDisconnect(int client){ team[client]=0; }
public void Team(Event e,const char[] name,bool silent){
    int i=GetClientOfUserId(e.GetInt("userid"));
    if(i>0) team[i]=0;
}
public void Spawn(Event e,const char[] name,bool silent){
    if(ready && enabled) CreateTimer(0.18,Later,e.GetInt("userid"),TIMER_FLAG_NO_MAPCHANGE);
}
public Action Later(Handle timer,int id){
    int i=GetClientOfUserId(id);
    if(i>0 && ready && enabled) Apply(i,true);
    return Plugin_Stop;
}
void SyncDuel(){
    if(!ready || !enabled) return;
    if(duel==null) duel=FindConVar("sm_duel_player_models");
    if(duel!=null && !owned) {oldMode=duel.IntValue;owned=true;duel.IntValue=0;}
}
void ReleaseDuel(){
    if(owned && duel!=null && duel.IntValue==0) duel.IntValue=oldMode;
    owned=false;
}
bool Eligible(int i){
    return IsClientInGame(i) && !IsClientSourceTV(i) && !IsClientReplay(i) && IsPlayerAlive(i) && (GetClientTeam(i)==CS_TEAM_T || GetClientTeam(i)==CS_TEAM_CT);
}
void Apply(int i,bool on){
    if(!Eligible(i))return;
    char current[PLATFORM_MAX_PATH], target[PLATFORM_MAX_PATH];
    GetClientModel(i,current,sizeof(current));
    int side=GetClientTeam(i);
    bool duo=StrEqual(current,TT,false) || StrEqual(current,CT,false);
    if(on){
        if(!duo && current[0]!='\0'){
            strcopy(saved[i],sizeof(saved[]),current); team[i]=side;
        }
        if(side==CS_TEAM_T) strcopy(target,sizeof(target),TT);
        else strcopy(target,sizeof(target),CT);
    }else{
        if(!duo) return;
        if(team[i]==side && IsModelPrecached(saved[i])) strcopy(target,sizeof(target),saved[i]);
        else if(side==CS_TEAM_T) strcopy(target,sizeof(target),"models/player/t_leet.mdl");
        else strcopy(target,sizeof(target),"models/player/ct_urban.mdl");
        team[i]=0;
    }
    if(!StrEqual(current,target,false) && IsModelPrecached(target)) SetEntityModel(i,target);
}
public Action Maintain(Handle timer){
    if(ready && enabled){
        SyncDuel();
        for(int i=1;i<=MaxClients;i++) Apply(i,true);
    }
    return Plugin_Continue;
}
void Change(int client,bool on){
    if(on && !ready){ ReplyToCommand(client,"[Duo] Файлы моделей недоступны. Проверьте журнал SourceMod."); return; }
    if(!on && !FileExists(state)){
        File f=OpenFile(state,"w");
        if(f==null){ReplyToCommand(client,"[Duo] Не удалось сохранить настройку.");return;}
        f.WriteLine("0");delete f;
    }
    if(on && FileExists(state) && !DeleteFile(state)){ ReplyToCommand(client,"[Duo] Не удалось сохранить настройку.");return; }
    enabled=on;
    if(on) SyncDuel(); else ReleaseDuel();
    if(ready) for(int i=1;i<=MaxClients;i++) Apply(i,on);
    LogAction(client,-1,"Meme Duo enabled=%d",on);
    ShowActivity2(client,"[Duo] ",on ? "Модели включены" : "Модели отключены");
}
public Action Toggle(int client,int args){
    char mode[16];GetCmdArg(1,mode,sizeof(mode));
    if(!args) Change(client,!enabled);
    else if(StrEqual(mode,"0") || StrEqual(mode,"1")) Change(client,mode[0]=='1');
    else ReplyToCommand(client,"[Duo] enabled=%d ready=%d. sm_duo 1 / sm_duo 0",enabled,ready);
    return Plugin_Handled;
}
public void OnAdminMenuReady(Handle menu){
    TopMenu m=TopMenu.FromHandle(menu);
    if(m==admin)return;
    admin=m;
    TopMenuObject cat=m.FindCategory(ADMINMENU_SERVERCOMMANDS);
    if(cat!=INVALID_TOPMENUOBJECT) m.AddItem("sm_duo",MenuItem,cat,"sm_duo",ADMFLAG_GENERIC);
}
public void MenuItem(TopMenu menu,TopMenuAction action,TopMenuObject obj,int client,char[] buffer,int length){
    if(action==TopMenuAction_DisplayOption) strcopy(buffer,length,enabled ? "Отключить модели Duo" : "Включить модели Duo");
    else if(action==TopMenuAction_SelectOption && CheckCommandAccess(client,"sm_duo",ADMFLAG_GENERIC)){
        Change(client,!enabled); menu.Display(client,TopMenuPosition_LastCategory);
    }
}
public void OnLibraryRemoved(const char[] lib){ if(StrEqual(lib,"adminmenu"))admin=null; }
public void OnPluginEnd(){
    ReleaseDuel();
    if(ready) for(int i=1;i<=MaxClients;i++) Apply(i,false);
}
