; --- bulk insert K atoms: (r K (mod K 10)), (r K-1 ...), ..., (r 1 ...)
(= (addK $K)
   (if (== $K 0)
       done
       (let* (($K10 (% $K 10))
              ($t (add-atom &self (r $K $K10))))
              (addK (- $K 1)))))


(= (q-all)
   (collapse (match &self (r $x $y) (r $x $y))))

!(addK 1000000)
!(test (length (q-all)) 1000000)
