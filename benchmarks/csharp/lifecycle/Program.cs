using System.Diagnostics;
RuntimeStats.Start();
static bool Batch(int seed){
    var v=new List<int>();
    for(int i=0;i<16384;i++)v.Add((i*40503+seed)&16383);
    for(int i=0;i<16384;i++)if(v[i]!=((i*40503+seed)&16383))return false;
    return true;
}
var origin=Stopwatch.GetTimestamp();int seed=173;
for(int sec=1;sec<=int.Parse(args[0]);sec++){
    var bins=new int[256];long elapsed;
    do{
        var start=Stopwatch.GetTimestamp();if(!Batch(seed))throw new Exception("checksum");
        var end=Stopwatch.GetTimestamp();
        long ns=(end-start)*1000000000L/Stopwatch.Frequency;
        int s=0;while(ns>=16 && s<30){ns/=2;s++;}bins[Math.Min(255,s*8+(int)ns)]++;
        seed=(seed+1)&16383;elapsed=(end-origin)/Stopwatch.Frequency*1000000000L+(end-origin)%Stopwatch.Frequency*1000000000L/Stopwatch.Frequency;
    }while(elapsed<sec*1000000000L);
    Console.WriteLine($"{elapsed} {string.Join(" ",bins)}");
}
