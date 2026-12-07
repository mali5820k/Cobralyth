import java.nio.file.*;
import java.util.*;

public class CollectionsBench {
    record GroupedKey(int id) { @Override public int hashCode(){ return id/16; } }
    static int op,n,seed;
    static int key(int i) {return (i*40503+seed)&(n-1);}
    static void sample() throws java.io.IOException {
        int[] a=new int[n];
        var vector=new ArrayList<Integer>(); var list=new LinkedList<Integer>();
        var map=new HashMap<Integer,Integer>(); var set=new HashSet<Integer>();
        String[] text={"ab\0x","ab\0y"};
        for(int i=0;i<n;i++) {
            if(op==4) map.put(key(i),0);
            if(op==5) set.add(key(i));
            if(op==8 || op==9 || op==15) a[i]=key(i);
        }
        int[] copy=op==15 ? new int[n] : null;
        String[] material=new String[3];
        if(op==16){String[] files={"haystack.bin","hit.bin","miss.bin"};for(int i=0;i<3;i++)
            material[i]=new String(Files.readAllBytes(Path.of(files[i])),java.nio.charset.StandardCharsets.ISO_8859_1);}
        var collisions=new HashMap<GroupedKey,Integer>(op==12?n*2:0);
        if(op==11){list.add(-1);list.add(-2);list.add(-3);}
        var cursor=list.listIterator(op==11?1:0);
        double real=seed;
        long sum=0,start=System.nanoTime();
        switch(op) {
            case 1 -> {for(int i=0;i<n;i++) a[key(i)]=i; for(int i=0;i<n;i++) sum+=a[key(i)];}
            case 2 -> {for(int i=0;i<n;i++) vector.add(key(i));}
            case 3 -> {for(int i=0;i<n;i++) list.addLast(key(i));}
            case 4 -> {for(int i=0;i<n;i++) map.put(key(i),i+1);}
            case 5 -> {for(int i=0;i<n;i++) if(!set.contains(key(i)+n)) sum++;}
            case 6 -> {for(int i=0;i<n;i++) sum+=1+text[key(i)&1].indexOf("\0x");}
            case 7 -> {sum=seed;for(int i=0;i<n;i++) sum=(sum*1664525+1013904223)%2147483647;}
            case 8 -> Arrays.sort(a);
            case 9 -> copy=a.clone();
            case 10 -> {for(int i=0;i<n;i++) list.addFirst(key(i));}
            case 11 -> {for(int i=0;i<n;i++){cursor.add(key(i));if(cursor.previous()==key(i)) sum++;cursor.remove();}}
            case 12 -> {for(int i=0;i<n;i++) collisions.put(new GroupedKey(key(i)),i+1);}
            case 13 -> {for(int i=0;i<n;i++) real=(real+key(i))*0.5;}
            case 15 -> System.arraycopy(a,0,copy,0,n);
            case 16 -> {for(int i=0;i<n;i++){int k=key(i);sum+=1+material[0].indexOf(material[1+(k&1)],k&31);}}
            default -> throw new IllegalArgumentException();
        }
        long ns=System.nanoTime()-start; int j=0;
        if(op==2) for(int x:vector) if(x==key(j++)) sum++;
        if(op==3) for(int x:list) if(x==key(j++)) sum++;
        if(op==4) for(int i=0;i<n;i++) if(map.get(key(i))==i+1) sum++;
        if(op==8) for(int i=0;i<n;i++) if(a[i]==i) sum++;
        if(op==9||op==15){copy[0]=-1;for(int i=0;i<n;i++)if(a[i]==key(i)&&copy[i]==(i==0?-1:key(i)))sum++;}
        if(op==10)for(int x:list)if(x==key(n-1-j++))sum++;
        if(op==11 && (list.size()!=3 || cursor.next()!=-2))throw new IllegalStateException("cursor");
        if(op==12)for(int i=0;i<n;i++)if(collisions.get(new GroupedKey(key(i)))==i+1)sum++;
        if(op==13)sum=(long)(real*1024);
        System.out.println(ns+" "+((op==1||op==11)?2*n:n)+" "+sum);
    }
    public static void main(String[] args) throws Exception {
        var config=Files.readString(Path.of("case.input")).trim().split("\\s+");
        op=Integer.parseInt(config[0]);n=Integer.parseInt(config[1]);seed=Integer.parseInt(config[2]);
        for(int k=0;k<Integer.parseInt(config[3]);k++) sample();
    }
}
