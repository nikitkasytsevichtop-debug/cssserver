#pragma semicolon 1
#pragma newdecls required
#include <sourcemod>
#include <sdktools>
public Plugin myinfo = {name="Duo Welcome",author="Duo",description="Play once per connection",version="1.0.0"};
#define MUSIC "memeduo/welcome_v1.wav"
bool active;
public void OnMapStart(){
    active=false;
    if(!FileExists("sound/" ... MUSIC,true)){
        LogError("Missing sound/" ... MUSIC);return;
    }
    AddFileToDownloadsTable("sound/" ... MUSIC);
    active=PrecacheSound(MUSIC,true);
    LogToFileEx("addons/sourcemod/logs/memeduo.log","DUO_MUSIC active=%d",active);
}
public void OnMapEnd(){active=false;}
public void OnClientPutInServer(int client){
    if(active && !IsFakeClient(client)) CreateTimer(1.8,Welcome,GetClientSerial(client),TIMER_FLAG_NO_MAPCHANGE);
}
public Action Welcome(Handle t,int serial){
    int i=GetClientFromSerial(serial);
    if(active && i>0 && IsClientInGame(i) && !IsFakeClient(i))
        EmitSoundToClient(i,MUSIC,SOUND_FROM_PLAYER,SNDCHAN_STATIC,SNDLEVEL_NONE,SND_NOFLAGS,0.65);
    return Plugin_Stop;
}
