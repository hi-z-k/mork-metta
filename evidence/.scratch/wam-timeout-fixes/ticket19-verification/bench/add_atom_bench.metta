(= (addK $K)
   (if (== $K 0)
       done
       (let* (($K10 (% $K 10))
              ($t (add-atom &self (r $K $K10))))
             (addK (- $K 1)))))
!(addK 20000)
!(length (collapse (match &self (r $x $y) (r $x $y))))
