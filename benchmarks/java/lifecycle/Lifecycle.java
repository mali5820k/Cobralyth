import java.util.ArrayList;
public class Lifecycle{
    static boolean batch(int seed, int kind){
        if(kind==2){
            var m=new java.util.HashMap<Integer,Integer>();
            for(int i=0;i<16384;i++)m.put(((i*40503+seed)&16383),i+1);
            for(int i=0;i<16384;i++)if(m.get(((i*40503+seed)&16383))!=i+1)return false;
            return true;
        }
        if(kind==3){
            var s=new java.util.HashSet<Integer>();
            for(int i=0;i<16384;i++)s.add(((i*40503+seed)&16383));
            for(int i=0;i<16384;i++)if(!s.contains(((i*40503+seed)&16383)))return false;
            return true;
        }
        var list=new ArrayList<Integer>();
        for(int i=0;i<16384;i++)list.add((i*40503+seed)&16383);
        for(int i=0;i<16384;i++)if(list.get(i)!=((i*40503+seed)&16383))return false;
        return true;
    }
    public static void main(String[] args){
        int kind=args.length>1?Integer.parseInt(args[1]):1;
        if(kind<1 || kind>3)throw new IllegalArgumentException();
        bench.RuntimeStats.start();long origin=System.nanoTime();int seed=173;
        for(int sec=1;sec<=Integer.parseInt(args[0]);sec++){
            int[] bins=new int[256];long end;
            do{long start=System.nanoTime();if(!batch(seed, kind))throw new AssertionError();end=System.nanoTime();
                long ns=end-start;int s=0;while(ns>=16 && s<30){ns/=2;s++;}bins[Math.min(255,s*8+(int)ns)]++;
                seed=(seed+1)&16383;
            }while(end-origin<sec*1000000000L);
            StringBuilder row=new StringBuilder().append(end-origin);for(int n:bins)row.append(' ').append(n);
            System.out.println(row);
        }
    }
}
