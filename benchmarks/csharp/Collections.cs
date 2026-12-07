using System.Diagnostics;
var argsIn = File.ReadAllText("case.input").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).Select(int.Parse).ToArray();
int op=argsIn[0], n=argsIn[1], seed=argsIn[2];
int Key(int i) => (i*40503+seed)&(n-1);
for(int trial=0; trial<argsIn[3]; trial++) {
    var a=new int[n]; var v=new List<int>(); var l=new LinkedList<int>();
    var m=new Dictionary<int,int>(); var s=new HashSet<int>();
    string[] text={"ab\0x","ab\0y"};
    for(int i=0;i<n;i++) {
        if(op==4) m[Key(i)]=0;
        if(op==5) s.Add(Key(i));
        if(op==8 || op==9 || op==15) a[i]=Key(i);
    }
    int[]? copy=op==15 ? new int[n] : null;LinkedListNode<int>? cursor=null;
    var collisions=new Dictionary<GroupedKey,int>(op==12?n:0);double real=seed;
    if(op==11){l.AddLast(-1);cursor=l.AddLast(-2);l.AddLast(-3);}
    byte[][] material=op==16 ? new[]{"haystack.bin","hit.bin","miss.bin"}.Select(File.ReadAllBytes).ToArray() : [];
    long sum=0;
    var start=Stopwatch.GetTimestamp();
    switch(op) {
        case 1: for(int i=0;i<n;i++) a[Key(i)]=i;
                for(int i=0;i<n;i++) sum+=a[Key(i)]; break;
        case 2: for(int i=0;i<n;i++) v.Add(Key(i)); break;
        case 3: for(int i=0;i<n;i++) l.AddLast(Key(i)); break;
        case 4: for(int i=0;i<n;i++) m[Key(i)]=i+1; break;
        case 5: for(int i=0;i<n;i++) if(!s.Contains(Key(i)+n)) sum++; break;
        case 6: for(int i=0;i<n;i++) sum+=1+text[Key(i)&1].IndexOf("\0x",StringComparison.Ordinal); break;
        case 7: sum=seed; for(int i=0;i<n;i++) sum=(sum*1664525+1013904223)%2147483647; break;
        case 8: Array.Sort(a); break;
        case 9: copy=(int[])a.Clone();break;
        case 10: for(int i=0;i<n;i++)l.AddFirst(Key(i));break;
        case 11: for(int i=0;i<n;i++){var node=l.AddBefore(cursor!,Key(i));if(node.Value==Key(i))sum++;l.Remove(node);}break;
        case 12: for(int i=0;i<n;i++)collisions[new GroupedKey(Key(i))]=i+1;break;
        case 13: for(int i=0;i<n;i++)real=(real+Key(i))*0.5;break;
        case 15: a.CopyTo(copy!,0);break;
        case 16: for(int i=0;i<n;i++){
            int k=Key(i), off=k&31;
            int at=material[0].AsSpan(off).IndexOf(material[1+(k&1)].AsSpan());
            if(at>=0)sum+=1+off+at;
        }break;
        default: throw new ArgumentException();
    }
    long ns=(Stopwatch.GetTimestamp()-start)*1000000000L/Stopwatch.Frequency;
    int j=0;
    if(op==2) foreach(int x in v) if(x==Key(j++)) sum++;
    if(op==3) foreach(int x in l) if(x==Key(j++)) sum++;
    if(op==4) for(int i=0;i<n;i++) if(m[Key(i)]==i+1) sum++;
    if(op==8) for(int i=0;i<n;i++) if(a[i]==i) sum++;
    if(op==9||op==15){copy![0]=-1;for(int i=0;i<n;i++)if(a[i]==Key(i)&&copy[i]==(i==0?-1:Key(i))) sum++;}
    if(op==10)foreach(int x in l)if(x==Key(n-1-j++))sum++;
    if(op==11 && (l.Count!=3 || cursor!.Value!=-2))throw new InvalidOperationException("cursor");
    if(op==12)for(int i=0;i<n;i++)if(collisions[new GroupedKey(Key(i))]==i+1)sum++;
    if(op==13)sum=(long)(real*1024);
    Console.WriteLine($"{ns} {((op==1||op==11)?2*n:n)} {sum}");
}
readonly record struct GroupedKey(int Id) { public override int GetHashCode() => Id/16; }
