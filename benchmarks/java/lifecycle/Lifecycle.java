import java.util.ArrayList;
public class Lifecycle{
    static boolean batch(int seed){
        var list=new ArrayList<Integer>();
        for(int i=0;i<16384;i++)list.add((i*40503+seed)&16383);
        for(int i=0;i<16384;i++)if(list.get(i)!=((i*40503+seed)&16383))return false;
        return true;
    }
    public static void main(String[] args){
        bench.RuntimeStats.start();long origin=System.nanoTime();int seed=173;
        for(int sec=1;sec<=Integer.parseInt(args[0]);sec++){
            int[] bins=new int[256];long end;
            do{long start=System.nanoTime();if(!batch(seed))throw new AssertionError();end=System.nanoTime();
                long ns=end-start;int s=0;while(ns>=16 && s<30){ns/=2;s++;}bins[Math.min(255,s*8+(int)ns)]++;
                seed=(seed+1)&16383;
            }while(end-origin<sec*1000000000L);
            StringBuilder row=new StringBuilder().append(end-origin);for(int n:bins)row.append(' ').append(n);
            System.out.println(row);
        }
    }
}
